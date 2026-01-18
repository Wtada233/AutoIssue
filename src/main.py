import os
import json
import requests
import argparse
import time
from pathlib import Path
from typing import List, Dict, Any

class ConfigLoader:
    def __init__(self, config_path: str):
        with open(config_path, 'r', encoding='utf-8') as f:
            self.config = json.load(f)

    def get(self, key: str, default=None):
        return self.config.get(key, default)

class GitHubFetcher:
    def __init__(self, config: ConfigLoader):
        self.issue_api_url = config.get("issue_api_url")
        self.base_url = config.get("github_api_url", "https://api.github.com/repos")
        self.repo = config.get("upstream_repo")
        self.token = config.get("github_token")
        self.detection_type = config.get("detection_type", "all").lower()
        self.repo_name = self.repo or ""

        # 定义issue类型映射表。
        self.label_map = {
            "bug": ["bug", "error", "fault", "fix"],
            "feature": ["feature", "enhancement", "request", "new-feature"]
        }

    def fetch_issues(self) -> List[Dict]:
        if self.issue_api_url:
            # 仅支持占位符替换: {REPO_NAME}
            url = self.issue_api_url.replace("{REPO_NAME}", self.repo_name)
        else:
            url = f"{self.base_url.rstrip('/')}/{self.repo}/issues"
        headers = {"Accept": "application/vnd.github.v3+json"}
        if self.token:
            headers["Authorization"] = f"token {self.token}"
        
        params = {
            "state": "open",
            "per_page": 100,
            "sort": "updated"
        }

        print(f"[*] Fetching issues from {self.repo} (Type: {self.detection_type})...")
        try:
            response = requests.get(url, headers=headers, params=params)
            response.raise_for_status()
            issues = response.json()
            
            filtered_issues = []
            for issue in issues:
                if 'pull_request' in issue:
                    continue
                
                labels = [l['name'].lower() for l in issue.get('labels', [])]
                
                if self.detection_type == 'all':
                    filtered_issues.append(issue)
                else:
                    # Get the list of allowed labels for the specified detection_type
                    target_labels = self.label_map.get(self.detection_type, [self.detection_type])
                    if any(target in labels for target in target_labels):
                        filtered_issues.append(issue)

            print(f"[*] Filtered {len(filtered_issues)} issues matching '{self.detection_type}'.")
            return filtered_issues

        except Exception as e:
            print(f"[!] Error fetching GitHub issues: {e}")
            return []

class LocalReader:
    def __init__(self, config: ConfigLoader, config_dir: Path):
        raw_path = config.get("local_project_path")
        self.root_path = (config_dir / raw_path).resolve()
        self.ignore_patterns = set(config.get("ignore_patterns", []))
        self.target_extensions = set(config.get("target_extensions", []))
        self.max_chars = config.get("max_context_chars", 500000)

    def _should_ignore(self, path: Path) -> bool:
        path_str = str(path)
        for pattern in self.ignore_patterns:
            if pattern in path.parts or pattern in path_str:
                return True
        for part in path.parts:
            if part.startswith('.'):
                return True
        return False

    def read_codebase(self) -> str:
        print(f"[*] Reading local codebase from: {self.root_path}")
        code_content = []
        current_total_chars = 0
        
        if not self.root_path.exists():
            print(f"[!] Local path {self.root_path} does not exist.")
            return ""

        for root, dirs, files in os.walk(self.root_path):
            # Filter directories in-place to prevent os.walk from entering ignored dirs
            dirs[:] = [d for d in dirs if not self._should_ignore(Path(root) / d)]
            
            root_path = Path(root)
            for file in files:
                if file.startswith('.'): continue
                file_path = root_path / file
                
                if file_path.suffix not in self.target_extensions:
                    continue
                if file in self.ignore_patterns:
                    continue

                try:
                    relative_path = file_path.relative_to(self.root_path)
                    content = file_path.read_text(encoding='utf-8', errors='ignore')
                    
                    file_text = f"--- File: {relative_path} ---\n{content}\n"
                    if current_total_chars + len(file_text) > self.max_chars:
                        print(f"[*] Context limit reached ({self.max_chars} chars). Stopping read.")
                        return "\n".join(code_content) + f"\n\n[WARNING: Context truncated at {self.max_chars} chars]"
                    
                    code_content.append(file_text)
                    current_total_chars += len(file_text)
                except Exception as e:
                    print(f"[!] Error reading file {file_path}: {e}")

        summary = "\n".join(code_content)
        print(f"[*] Codebase loaded. Total characters: {len(summary)}")
        return summary

class LLMAnalyzer:
    def __init__(self, config: ConfigLoader):
        self.provider = config.get("provider", "gemini").lower()
        self.model_name = config.get("model_name", "deepseek-chat")
        self.api_key = config.get("api_key")
        self.base_url = config.get("base_url")
        self.system_prompt = config.get("system_prompt")
        self.current_model = self.model_name

    def _get_request_config(self, model: str, prompt: str):
        if self.provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self.api_key}"
            headers = {"Content-Type": "application/json"}
            payload = {
                "contents": [{"parts": [{"text": self.system_prompt + "\n\n" + prompt}]}],
                "generationConfig": {"temperature": 0.0}
            }
            return url, headers, payload
        else:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            }
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": prompt}
                ],
                "temperature": 0.0
            }
            return url, headers, payload

    def check_issue(self, issue: Dict, codebase_context: str) -> bool:
        title = issue.get('title', 'No Title')
        body = issue.get('body', 'No Description')
        
        user_prompt = f"""
I will provide you with a GITHUB ISSUE and my LOCAL CODEBASE.
Your task is to determine if the issue is still UNRESOLVED or APPLICABLE to my local code.

GITHUB ISSUE:
Title: {title}
Description:
{body}

LOCAL CODEBASE:
{codebase_context}

CRITICAL INSTRUCTIONS:
1. If the code related to the issue has been REMOVED, REPLACED (e.g., switched from pagefind to another tool), or already fixed, return 'false'.
2. If you find clear evidence that the bug is still present or the feature is missing, return 'true'.
3. If the issue is completely irrelevant to the current codebase structure, return 'false'.
4. Return ONLY 'true' or 'false'.
"""
        
        max_retries = 5
        base_delay = 2
        attempt = 0
        
        while attempt <= max_retries:
            url, headers, payload = self._get_request_config(self.current_model, user_prompt)
            try:
                response = requests.post(url, headers=headers, json=payload)
                
                if response.status_code == 400:
                    print(f"    [!] 400 Bad Request: {response.text}")
                    return False

                if response.status_code == 429:
                    delay = base_delay * (2 ** attempt)
                    print(f"    [!] Rate limit hit. Retrying in {delay}s...")
                    time.sleep(delay)
                    attempt += 1
                    continue

                response.raise_for_status()
                result = response.json()
                
                try:
                    if self.provider == "gemini":
                        answer = result['candidates'][0]['content']['parts'][0]['text']
                    else:
                        answer = result['choices'][0]['message']['content']
                    
                    answer = answer.strip().lower()
                    print(f"    -> Analysis (via {self.current_model}): {answer}")
                    return "true" in answer
                except (KeyError, IndexError):
                    print(f"    [!] Unexpected API response format: {result}")
                    return False

            except Exception as e:
                print(f"    [!] LLM API Error: {e}")
                attempt += 1
                time.sleep(base_delay)
        
        return False

def main():
    parser = argparse.ArgumentParser(description="AutoIssue Detector")
    parser.add_argument("--config", default="../config.json", help="Path to config.json")
    args = parser.parse_args()

    # Move to src directory logic handling or path resolution
    base_dir = Path(__file__).parent
    config_path = (base_dir / args.config).resolve()
    
    print("--- AutoIssue Tool Started ---")
    if not config_path.exists():
        print(f"[!] Config file not found at {config_path}")
        return

    config = ConfigLoader(str(config_path))
    
    # 1. Fetch Issues
    fetcher = GitHubFetcher(config)
    issues = fetcher.fetch_issues()
    print(f"[*] Found {len(issues)} candidate issues.")

    if not issues:
        print("No issues to process.")
        return

    # 2. Read Local Codebase
    # Pass config_path.parent to resolve paths relative to the config file
    reader = LocalReader(config, config_path.parent)
    codebase_context = reader.read_codebase()
    
    # Optimization: If codebase is too large, you might want to truncate or summarize.
    # For Gemini 1.5/2.0 context window, < 1M tokens is usually fine for a blog template.
    
    # 3. Analyze with LLM
    analyzer = LLMAnalyzer(config)
    detected_issues = []

    for issue in issues:
        print(f"[*] Analyzing Issue #{issue['number']}: {issue['title']}")
        is_unresolved = analyzer.check_issue(issue, codebase_context)
        
        if is_unresolved:
            detected_issues.append({
                "name": f"#{issue['number']} {issue['title']}",
                "content": issue.get('body', '')
            })

    # 4. Output Result
    output_file = config.get("output_file", "issues.json")
    # Resolve output file relative to where script is run, or absolute
    output_path = Path(output_file) 
    
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(detected_issues, f, indent=2, ensure_ascii=False)

    print(f"--- Complete. Found {len(detected_issues)} unresolved issues. ---")
    print(f"Results saved to: {output_path.absolute()}")

if __name__ == "__main__":
    main()
