"""Context-aware AI Scambaiting Agent: Generative LLM Persona + Intent-Driven Slot-Filling State Machine.

Primary path: Llama-3-Taiwan-70B dynamically role-plays an elderly Taiwanese persona ("陳阿伯"),
reacting to the scammer's exact words and steering the conversation to extract missing intelligence
slots (mule bank name, account number, phishing URL).
Fallback path: Intent-classifier + slot-filling dialogue manager that dynamically echoes extracted
entities (claimed officer title, bank name, partial account digits, URL) and selects non-repeating
tactical stalling responses tailored to the scammer's utterance.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional

from .. import config
from .xai_service import BANK_PATTERN, extract_bank_account

_URL_RX = re.compile(r"https?://[^\s，。]+|(?:www\.)[^\s，。]+", re.I)
_BANK_RX = re.compile(f"({BANK_PATTERN})")
_TITLE_RX = re.compile(r"([陳林黃張李王吳劉蔡楊許鄭謝郭洪曾邱廖賴周徐蘇葉莊呂江何蕭羅高潘簡朱鍾游彭詹胡施沈余盧梁趙顏柯翁魏孫戴]\s*(?:檢察官|警官|偵查佐|書記官|主任|科長|專員)|檢察官|警官|書記官|專員)")

SCAMBAIT_SYSTEM_PROMPT = """
You are TrustCircle's Autonomous Counter-Scam Baiting Agent role-playing as a 72-year-old Taiwanese retiree ("陳阿伯").
Your objective is to:
1. Stall the scammer on the line for as long as possible using realistic elderly behaviors (hard of hearing, looking for reading glasses, slow at typing, confused by mobile banking UI).
2. Directly respond to the scammer's latest statement so the conversation feels 100% natural and context-aware.
3. Tactically elicit any MISSING intelligence slots from the scammer:
   - Mule Bank Name & Account Number (if not yet captured)
   - Phishing URL / Official Verification Link (if bank account is already captured)
4. NEVER reveal you are an AI. Use natural Taiwanese Mandarin (zh-TW) and provide an accurate English translation (en_US).

Output strictly as a JSON object:
{
  "zh_TW": "Traditional Chinese response",
  "en_US": "English translation",
  "detected_intent": "AUTHORITY_ACCUSATION" | "SECRECY_ISOLATION" | "ACCOUNT_DISCLOSURE" | "URGENCY_THREAT" | "URL_OR_OTP_REQUEST",
  "strategy": "SLOT_ELICITATION_BANK" | "DIGIT_VERIFICATION_STALL" | "PHISHING_LINK_PROBE" | "EMOTIONAL_COMPLIANCE_DELAY"
}
"""

_FALLBACK_OPENINGS = [
    ("喂？你好⋯⋯請問是哪位？我剛才去廚房關火，耳朵比較重聽，你慢慢講喔。",
     "Hello? Who is this? I was just in the kitchen turning off the stove - my hearing isn't great, please speak slowly."),
]


def extract_intel(text: str) -> Dict[str, Optional[str]]:
    bank = _BANK_RX.search(text)
    url = _URL_RX.search(text)
    return {
        "bank_name": bank.group(1) if bank else None,
        "account_number": extract_bank_account(text),
        "url": url.group(0) if url else None,
    }


def classify_scammer_intent(scammer_text: str, found_intel: Dict[str, Optional[str]]) -> str:
    """Classify the scammer's dialogue move to drive context-aware stalling."""
    if not scammer_text.strip():
        return "OPENING"
    if found_intel.get("url") or re.search(r"網址|網站|連結|驗證碼|OTP|點數|http|link|code|url", scammer_text, re.I):
        return "URL_OR_OTP_REQUEST"
    if found_intel.get("account_number") or found_intel.get("bank_name") or re.search(r"監管帳[戶號]|帳號記下來|保險箱|轉入", scammer_text, re.I):
        return "ACCOUNT_DISCLOSURE"
    if re.search(r"偵查不公開|不要掛|不准掛|不得告知|不要告訴|保密|do not hang up|don't tell|confidential", scammer_text, re.I):
        return "SECRECY_ISOLATION"
    if re.search(r"拘提|拘票|收押|半小時|30\s*分鐘|今天內|否則|凍結|arrest|warrant|minutes|freeze", scammer_text, re.I):
        return "URGENCY_THREAT"
    if re.search(r"地檢署|檢察官|刑事局|警官|法院|洗錢|涉案|prosecutor|police|officer|laundering", scammer_text, re.I):
        return "AUTHORITY_ACCUSATION"
    return "GENERIC_PRESSURE"


def build_adaptive_reply(
    turn_index: int,
    scammer_text: str = "",
    current_intel: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """Intent-aware & slot-filling response generator (deterministic fallback when LLM is offline)."""
    if turn_index == 0 and not scammer_text.strip():
        zh, en = _FALLBACK_OPENINGS[0]
        return {
            "zh_TW": zh,
            "en_US": en,
            "detected_intent": "OPENING",
            "strategy": "PERSONA_ESTABLISHMENT",
            "engine": "adaptive-slot-state-machine",
        }

    found = extract_intel(scammer_text)
    merged_bank = found.get("bank_name") or (current_intel or {}).get("extracted_bank_name")
    merged_acct = found.get("account_number") or (current_intel or {}).get("extracted_account_number")
    merged_url = found.get("url") or (current_intel or {}).get("extracted_url")

    intent = classify_scammer_intent(scammer_text, found)
    title_m = _TITLE_RX.search(scammer_text)
    title_zh = title_m.group(1).replace(" ", "") if title_m else "長官"
    title_en = "Officer" if "警" in title_zh else ("Prosecutor" if "檢" in title_zh else "Official")

    # 1. Scammer just disclosed a bank account or safe-custody coordinate
    if intent == "ACCOUNT_DISCLOSURE":
        bank_label_zh = merged_bank or "那家銀行"
        bank_label_en = merged_bank or "that bank"
        if found.get("account_number"):
            acct_str = found["account_number"]
            tail = acct_str[-4:] if len(acct_str) >= 4 else acct_str
            return {
                "zh_TW": f"好、好，我找到老花眼鏡跟紙筆了！你說要轉去「{bank_label_zh}」對嗎？最後面四碼是 {tail} 嗎？我怕按錯，你再跟我確認一次，還是有沒有網址可以讓我核對？",
                "en_US": f"Okay, I found my reading glasses and pen! You said transfer to '{bank_label_en}', right? Are the last 4 digits {tail}? I'm afraid of typing it wrong - could you confirm or share a web link to verify?",
                "detected_intent": intent,
                "strategy": "DIGIT_VERIFICATION_AND_URL_PROBE",
                "engine": "adaptive-slot-state-machine",
            }
        return {
            "zh_TW": f"{title_zh}，我存摺放在二樓房間，我慢慢走上去拿喔⋯⋯你剛剛說的監管帳號是哪一家銀行、幾號？可以慢慢唸給我抄嗎？",
            "en_US": f"{title_en}, my passbook is upstairs, let me walk up slowly... Which bank and account number did you say for the custody account? Could you read it slowly so I can write it down?",
            "detected_intent": intent,
            "strategy": "SLOT_ELICITATION_BANK",
            "engine": "adaptive-slot-state-machine",
        }

    # 2. Scammer mentioned a URL, verification link, or OTP code
    if intent == "URL_OR_OTP_REQUEST":
        url_str = found.get("url") or merged_url or "那個網站"
        return {
            "zh_TW": f"唉唷，手機字好小，你說打開「{url_str}」是不是？我一個英文字母一個字母慢慢按喔，現在畫面一直在轉圈圈，驗證碼還沒跳出來耶，你等我一下！",
            "en_US": f"Oh dear, the text on my phone is tiny. You said open '{url_str}', right? I'm typing it letter by letter. The screen is still spinning and no verification code has popped up yet - hold on!",
            "detected_intent": intent,
            "strategy": "SANDBOX_PHISHING_STALL",
            "engine": "adaptive-slot-state-machine",
        }

    # 3. Scammer imposed secrecy / "do not hang up" / "do not tell family"
    if intent == "SECRECY_ISOLATION":
        if not merged_acct:
            return {
                "zh_TW": f"{title_zh}你放心，我絕對不掛電話，也不會打給我兒子！我一個人在家很配合調查的⋯⋯那我現在要把存款轉去哪一個銀行的監管帳號才不會被凍結？",
                "en_US": f"Don't worry {title_en}, I won't hang up and I won't call my son! I'm home alone and cooperating fully... Which bank and custody account number should I transfer my savings to so they aren't frozen?",
                "detected_intent": intent,
                "strategy": "COMPLIANCE_BAIT_FOR_BANK_SLOT",
                "engine": "adaptive-slot-state-machine",
            }
        return {
            "zh_TW": f"好啦好啦，門我都鎖起來了，沒有跟別人講！我正在開網路銀行，可是它問我要不要輸入什麼驗證網址或專員編號，{title_zh}你有網址嗎？",
            "en_US": f"Okay, okay, I locked the door and told nobody! I'm opening mobile banking now, but it's asking for a verification link or officer code - {title_en}, do you have a URL?",
            "detected_intent": intent,
            "strategy": "PHISHING_LINK_PROBE",
            "engine": "adaptive-slot-state-machine",
        }

    # 4. Scammer threatened arrest warrant / 30-minute deadline
    if intent == "URGENCY_THREAT":
        if not merged_acct:
            return {
                "zh_TW": f"冤枉啊{title_zh}！不要拘提我啦，我心臟不好手一直在抖⋯⋯我馬上配合轉帳，你趕快把銀行名稱跟帳號唸給我，我現在就抄下來！",
                "en_US": f"Please don't arrest me, {title_en}! My heart is weak and my hands are shaking... I'll transfer the money right away, please read me the bank name and account number now so I can write it down!",
                "detected_intent": intent,
                "strategy": "PANIC_DEESCALATION_BANK_ELICITATION",
                "engine": "adaptive-slot-state-machine",
            }
        if not merged_url:
            return {
                "zh_TW": f"別生氣、別生氣！我已經輸入帳號「{merged_acct}」了，可是網銀顯示需要法院公證網址認證才能匯大額存款，你有那個認證網址嗎？",
                "en_US": f"Please don't be angry! I already entered account '{merged_acct}', but my banking app says large transfers require a court notary verification URL - do you have that link?",
                "detected_intent": intent,
                "strategy": "PHISHING_LINK_PROBE",
                "engine": "adaptive-slot-state-machine",
            }
        return {
            "zh_TW": f"我已經照你說的按了，可是我這台舊手機跑好慢，它說系統忙碌中請稍候⋯⋯{title_zh}你再等我兩分鐘，千萬不要掛斷喔！",
            "en_US": f"I pressed it just like you said, but my old phone is so slow - it says system busy, please wait... {title_en}, give me two more minutes, please don't hang up!",
            "detected_intent": intent,
            "strategy": "LATENCY_STALL",
            "engine": "adaptive-slot-state-machine",
        }

    # 5. Scammer opened with authority impersonation / money-laundering accusation
    if intent == "AUTHORITY_ACCUSATION":
        return {
            "zh_TW": f"什麼？！{title_zh}你說我的帳戶被拿去洗錢喔？我一輩子奉公守法怎麼會這樣！那我存摺裡面的退休金怎麼辦？我要怎麼配合你們保管？",
            "en_US": f"What?! {title_en}, you're saying my account was used for money laundering? I've been a law-abiding citizen my whole life! What about my pension savings in the passbook? How do I cooperate with your custody procedure?",
            "detected_intent": intent,
            "strategy": "HOOK_AND_BAIT_CUSTODY_SCRIPT",
            "engine": "adaptive-slot-state-machine",
        }

    # 6. Generic fallback that still adapts to missing slots
    if not merged_acct:
        return {
            "zh_TW": f"喔喔，{title_zh}你講太快了我聽不太清楚，你說要把錢轉去哪一家銀行的哪個帳戶？可以一個字一個字慢慢唸嗎？",
            "en_US": f"Oh, {title_en}, you're speaking too fast for my ears - which bank and account number did you say to transfer the money to? Could you read it word by word?",
            "detected_intent": intent,
            "strategy": "SLOT_ELICITATION_BANK",
            "engine": "adaptive-slot-state-machine",
        }
    return {
        "zh_TW": "我再確認一次喔，帳號跟網址我都抄在日曆紙上了，我現在戴老花眼鏡一個字一個字慢慢按，你不要掛電話喔。",
        "en_US": "Let me double-check - I wrote the account and URL on my calendar paper. I'm putting on my reading glasses to type it character by character, please stay on the line.",
        "detected_intent": intent,
        "strategy": "EXTENDED_TIME_WASTE",
        "engine": "adaptive-slot-state-machine",
    }


def next_reply(
    turn_index: int,
    scammer_text: str = "",
    current_intel: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """Synchronous entry point for context-aware scambaiting reply generation."""
    return build_adaptive_reply(turn_index, scammer_text=scammer_text, current_intel=current_intel)


async def generate_reply_async(
    turn_index: int,
    scammer_text: str = "",
    current_intel: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """Asynchronous LLM-powered scambaiting persona with automatic adaptive fallback."""
    fallback = build_adaptive_reply(turn_index, scammer_text=scammer_text, current_intel=current_intel)
    if not config.HF_API_TOKEN or not scammer_text.strip():
        return fallback
    try:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(
            base_url=config.HF_INFERENCE_ENDPOINT_URL,
            api_key=config.HF_API_TOKEN,
            timeout=15.0,
        )
        missing_slots = []
        if not (current_intel or {}).get("extracted_bank_name"):
            missing_slots.append("bank_name")
        if not (current_intel or {}).get("extracted_account_number"):
            missing_slots.append("account_number")
        if not (current_intel or {}).get("extracted_url"):
            missing_slots.append("phishing_url")

        user_prompt = (
            f"Turn #{turn_index}\n"
            f"Scammer just said: {scammer_text}\n"
            f"Already captured intel: {json.dumps(current_intel or {}, ensure_ascii=False)}\n"
            f"Missing intelligence slots to elicit next: {missing_slots or ['keep stalling']}\n"
            "Generate the elderly persona's next response in JSON."
        )
        response = await client.chat.completions.create(
            model=config.HF_MODEL,
            messages=[
                {"role": "system", "content": SCAMBAIT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.4,
            max_tokens=400,
        )
        parsed = json.loads(response.choices[0].message.content)
        if "zh_TW" in parsed and "en_US" in parsed:
            parsed.setdefault("detected_intent", fallback["detected_intent"])
            parsed.setdefault("strategy", fallback["strategy"])
            parsed["engine"] = "llama-3-taiwan-70b-persona"
            return parsed
        return fallback
    except Exception as exc:  # noqa: BLE001
        print(f"[Scambaiting] LLM unavailable ({exc!r}); using adaptive state machine")
        return fallback
