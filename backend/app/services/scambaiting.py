"""Scambaiting persona: an AI 'elderly victim' that stalls scammers and extracts financial coordinates."""
from __future__ import annotations

import re
from typing import Dict, Optional

from .xai_service import BANK_PATTERN, extract_bank_account

_URL_RX = re.compile(r"https?://[^\s，。]+|(?:www\.)[^\s，。]+", re.I)
_BANK_RX = re.compile(f"({BANK_PATTERN})")

_STALL_REPLIES = [
    ("喔喔，檢察官你說什麼？我耳朵不太好，可以再說一次嗎？",
     "Oh, Prosecutor, what did you say? My hearing is poor - could you repeat that?"),
    ("我要找老花眼鏡，等我一下喔⋯⋯你剛剛說要轉去哪個帳戶？",
     "Let me find my reading glasses... which account did you say to transfer to?"),
    ("好好好，我手機銀行不太會用，你可以把銀行名稱和帳號慢慢唸給我嗎？",
     "Okay okay, I am bad with mobile banking - can you read me the bank name and account number slowly?"),
    ("我再確認一次，帳號是哪一個？我怕寫錯。",
     "Let me double-check, what was the account number? I'm afraid to write it wrong."),
    ("網址怎麼打？我孫子不在，我一個字一個字慢慢輸入。",
     "How do I type the web address? My grandson is out, I'll type it letter by letter."),
]


def next_reply(turn_index: int) -> Dict[str, str]:
    zh, en = _STALL_REPLIES[turn_index % len(_STALL_REPLIES)]
    return {"zh_TW": zh, "en_US": en}


def extract_intel(text: str) -> Dict[str, Optional[str]]:
    bank = _BANK_RX.search(text)
    url = _URL_RX.search(text)
    return {
        "bank_name": bank.group(1) if bank else None,
        "account_number": extract_bank_account(text),
        "url": url.group(0) if url else None,
    }
