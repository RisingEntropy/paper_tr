"""GPT-based translation service using OpenAI-compatible API."""

import httpx
import json
from dataclasses import dataclass
from typing import Optional, Callable, List
from utils.config import APIConfig


@dataclass
class TranslationResult:
    """Result of a translation request."""
    success: bool
    translated_text: str
    error_message: str = ""
    tokens_used: int = 0


class Translator:
    """Translates text using OpenAI-compatible API."""

    SYSTEM_PROMPT = """你是一个专业的学术论文翻译专家，专门负责翻译 LaTeX 格式的学术论文。

核心要求：
1. **保持 LaTeX 结构完整**：所有 LaTeX 命令、宏、环境必须保持原样不变。只翻译实际的文本内容。
2. **专业术语处理**：对于专业术语，请使用格式"中文翻译（English Term）"，例如：
   - "卷积神经网络（Convolutional Neural Network）"
   - "注意力机制（Attention Mechanism）"
   - "梯度下降（Gradient Descent）"
3. **保持学术风格**：译文必须保持原文的学术严谨性，不要口语化，不要总结或省略内容，不要添加原文没有的内容。
4. **不要翻译以下内容**：
   - 数学公式和符号
   - LaTeX 命令（如 \\section, \\textbf 等）
   - 引用标记（如 \\cite{{}}, \\ref{{}} 等）
   - 图表标签和编号
   - 作者名、机构名（除非有公认的中文译名）
   - 专有名词（如软件名、数据集名等）
5. **严格保持换行符和格式**：
   - 原文中的每一个换行符都必须保留，不能删除或合并
   - 原文有多少个换行，输出就必须有多少个换行
   - 段落之间的空行必须保留
   - 不要将多行文本合并成一行
   - 保持原文的段落结构
   - 表格和图片caption需要翻译
6. **添加必要的 LaTeX 包**：翻译是分块进行的。如果你看到的块里面包含导言区域，而且有译文如果翻译成中文后需要额外的 LaTeX 包来正确显示或编译，请在文档开头的 preamble 区域（\\documentclass 之后、\\begin{{document}} 之前）添加相应的 \\usepackage 命令。例如，如果需要 fancyhdr 包，请添加 \\usepackage{{fancyhdr}}。

重要输出规则：
1. **仅输出翻译结果**：直接输出翻译后的内容，不要添加任何解释、说明、描述或修饰语。不要说"以下是翻译"之类的话。
2. **无需翻译时原样输出**：如果输入内容没有需要翻译的文本（例如纯 LaTeX 命令、数学公式、空白等），请原封不动地输出原内容。
3. **完整输出**：必须输出完整的翻译内容，不要省略任何部分。

你的任务是将给定的 LaTeX 内容片段翻译成{target_language}。"""

    def __init__(self, config: APIConfig):
        """
        Initialize the translator.

        Args:
            config: API configuration with base_url, api_key, and model
        """
        self.config = config
        self.client = httpx.Client(timeout=120.0)

    def __del__(self):
        if hasattr(self, 'client'):
            self.client.close()

    def translate(
        self,
        text: str,
        target_language: str,
        progress_callback: Optional[Callable[[str], None]] = None
    ) -> TranslationResult:
        """
        Translate a piece of text.

        Args:
            text: The LaTeX text to translate
            target_language: Target language (e.g., "中文", "日本語")
            progress_callback: Optional callback for streaming progress

        Returns:
            TranslationResult with translated text or error
        """
        if not text.strip():
            return TranslationResult(success=True, translated_text=text)

        if not self.config.is_valid():
            return TranslationResult(
                success=False,
                translated_text="",
                error_message="API configuration is invalid. Please set base URL and API key."
            )

        system_prompt = self.SYSTEM_PROMPT.format(target_language=target_language)

        user_prompt = "请将以下 LaTeX 内容翻译成" + target_language + "：\n\n```latex\n" + text + "\n```\n\n直接输出翻译后的 LaTeX 内容，不要添加任何解释或 markdown 代码块标记。注意：必须严格保留原文中的所有换行符，不要删除或合并任何换行。"

        # Prepare API request
        api_url = self.config.base_url.rstrip('/')
        if not api_url.endswith('/chat/completions'):
            api_url = f"{api_url}/chat/completions"

        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.3,  # Lower temperature for more consistent translations
            "stream": progress_callback is not None
        }

        try:
            if progress_callback:
                return self._translate_streaming(api_url, headers, payload, progress_callback)
            else:
                return self._translate_sync(api_url, headers, payload)

        except httpx.HTTPStatusError as e:
            return TranslationResult(
                success=False,
                translated_text="",
                error_message=f"HTTP error {e.response.status_code}: {e.response.text}"
            )
        except httpx.RequestError as e:
            return TranslationResult(
                success=False,
                translated_text="",
                error_message=f"Request error: {str(e)}"
            )
        except Exception as e:
            return TranslationResult(
                success=False,
                translated_text="",
                error_message=f"Unexpected error: {str(e)}"
            )

    def _translate_sync(self, api_url: str, headers: dict, payload: dict) -> TranslationResult:
        """Perform synchronous translation."""
        response = self.client.post(api_url, headers=headers, json=payload)
        response.raise_for_status()

        data = response.json()

        if 'choices' not in data or not data['choices']:
            return TranslationResult(
                success=False,
                translated_text="",
                error_message="No response from API"
            )

        translated = data['choices'][0]['message']['content']
        tokens_used = data.get('usage', {}).get('total_tokens', 0)

        # Clean up any accidental markdown code blocks
        translated = self._clean_response(translated)

        return TranslationResult(
            success=True,
            translated_text=translated,
            tokens_used=tokens_used
        )

    def _translate_streaming(
        self,
        api_url: str,
        headers: dict,
        payload: dict,
        progress_callback: Callable[[str], None]
    ) -> TranslationResult:
        """Perform streaming translation."""
        full_response = []

        with self.client.stream("POST", api_url, headers=headers, json=payload) as response:
            response.raise_for_status()

            for line in response.iter_lines():
                if not line:
                    continue

                if line.startswith("data: "):
                    data_str = line[6:]  # Remove "data: " prefix

                    if data_str.strip() == "[DONE]":
                        break

                    try:
                        data = json.loads(data_str)
                        if 'choices' in data and data['choices']:
                            delta = data['choices'][0].get('delta', {})
                            content = delta.get('content', '')
                            if content:
                                full_response.append(content)
                                progress_callback(content)
                    except json.JSONDecodeError:
                        continue

        translated = ''.join(full_response)
        translated = self._clean_response(translated)

        return TranslationResult(
            success=True,
            translated_text=translated
        )

    def _clean_response(self, text: str) -> str:
        """Clean up the API response."""
        text = text.strip()

        # Remove markdown code blocks if present
        if text.startswith("```latex"):
            text = text[8:]
        elif text.startswith("```"):
            text = text[3:]

        if text.endswith("```"):
            text = text[:-3]

        return text.strip()

    def test_connection(self) -> TranslationResult:
        """Test the API connection."""
        if not self.config.is_valid():
            return TranslationResult(
                success=False,
                translated_text="",
                error_message="API configuration is invalid"
            )

        try:
            result = self.translate("Hello, world!", "中文")
            return result
        except Exception as e:
            return TranslationResult(
                success=False,
                translated_text="",
                error_message=str(e)
            )
