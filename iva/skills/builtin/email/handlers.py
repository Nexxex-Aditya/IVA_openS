from __future__ import annotations

import email
import imaplib
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from email.header import decode_header
from typing import Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

EMAIL_PROVIDERS = {
    "gmail": {
        "imap": "imap.gmail.com",
        "smtp": "smtp.gmail.com",
        "smtp_port": 587
    },
    "outlook": {
        "imap": "outlook.office365.com",
        "smtp": "smtp.office365.com",
        "smtp_port": 587
    },
    "yahoo": {
        "imap": "imap.mail.yahoo.com",
        "smtp": "smtp.mail.yahoo.com",
        "smtp_port": 587
    }
}

def detect_provider(email_address: str) -> dict[str, Any]:
    email_lower = email_address.lower()
    
    if "gmail" in email_lower:
        return EMAIL_PROVIDERS["gmail"]
    elif "outlook" in email_lower or "hotmail" in email_lower:
        return EMAIL_PROVIDERS["outlook"]
    elif "yahoo" in email_lower:
        return EMAIL_PROVIDERS["yahoo"]
    
    return {}

def decode_email_header(header: str) -> str:
    if not header:
        return ""
    
    decoded_parts = decode_header(header)
    result = []
    
    for part, charset in decoded_parts:
        if isinstance(part, bytes):
            try:
                result.append(part.decode(charset or 'utf-8', errors='replace'))
            except:
                result.append(part.decode('utf-8', errors='replace'))
        else:
            result.append(part)
    
    return ' '.join(result)

def parse_email_message(msg) -> dict[str, Any]:
    subject = decode_email_header(msg.get("Subject", ""))
    from_addr = decode_email_header(msg.get("From", ""))
    to_addr = decode_email_header(msg.get("To", ""))
    date = msg.get("Date", "")
    
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            if content_type == "text/plain":
                try:
                    payload = part.get_payload(decode=True)
                    if payload:
                        body = payload.decode('utf-8', errors='replace')
                        break
                except:
                    pass
    else:
        try:
            payload = msg.get_payload(decode=True)
            if payload:
                body = payload.decode('utf-8', errors='replace')
        except:
            body = str(msg.get_payload())
    
    return {
        "subject": subject,
        "from": from_addr,
        "to": to_addr,
        "date": date,
        "body": body[:2000] if len(body) > 2000 else body,
        "has_attachments": msg.is_multipart()
    }

async def email_action(
    action: str,
    email_address: Optional[str] = None,
    password: Optional[str] = None,
    imap_server: Optional[str] = None,
    smtp_server: Optional[str] = None,
    to: Optional[str] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
    message_id: Optional[str] = None,
    search_query: Optional[str] = None,
    limit: int = 10,
    **kwargs
) -> dict[str, Any]:
    if not email_address or not password:
        return {
            "success": False,
            "error": "Email credentials required. Please provide email_address and password."
        }
    
    if not imap_server or not smtp_server:
        provider = detect_provider(email_address)
        if not imap_server:
            imap_server = provider.get("imap", "")
        if not smtp_server:
            smtp_server = provider.get("smtp", "")
    
    try:
        if action == "check_inbox":
            return await check_inbox(email_address, password, imap_server, limit)
        elif action == "read_email":
            return await read_email(email_address, password, imap_server, message_id)
        elif action == "send_email":
            return await send_email(email_address, password, smtp_server, to, subject, body)
        elif action == "search_emails":
            return await search_emails(email_address, password, imap_server, search_query, limit)
        elif action == "list_folders":
            return await list_folders(email_address, password, imap_server)
        else:
            return {"success": False, "error": f"Unknown action: {action}"}
    except Exception as e:
        logger.exception(f"Email action failed: {action}")
        return {"success": False, "error": str(e)}

async def check_inbox(
    email_address: str,
    password: str,
    imap_server: str,
    limit: int = 10
) -> dict[str, Any]:
    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(email_address, password)
        mail.select("INBOX")
        
        _, message_numbers = mail.search(None, "ALL")
        
        if not message_numbers[0]:
            mail.logout()
            return {
                "success": True,
                "email_count": 0,
                "emails": [],
                "message": "Inbox is empty"
            }
        
        nums = message_numbers[0].split()
        latest_nums = nums[-limit:] if len(nums) > limit else nums
        latest_nums.reverse()
        
        emails = []
        for num in latest_nums:
            _, msg_data = mail.fetch(num, "(RFC822)")
            email_body = msg_data[0][1]
            msg = email.message_from_bytes(email_body)
            
            parsed = parse_email_message(msg)
            parsed["id"] = num.decode()
            emails.append(parsed)
        
        mail.logout()
        
        return {
            "success": True,
            "email_count": len(emails),
            "emails": emails
        }
        
    except imaplib.IMAP4.error as e:
        return {"success": False, "error": f"IMAP error: {str(e)}"}
    except Exception as e:
        return {"success": False, "error": f"Failed to check inbox: {str(e)}"}

async def read_email(
    email_address: str,
    password: str,
    imap_server: str,
    message_id: str
) -> dict[str, Any]:
    if not message_id:
        return {"success": False, "error": "No message_id provided"}
    
    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(email_address, password)
        mail.select("INBOX")
        
        _, msg_data = mail.fetch(message_id.encode(), "(RFC822)")
        
        if not msg_data or not msg_data[0]:
            mail.logout()
            return {"success": False, "error": "Email not found"}
        
        email_body = msg_data[0][1]
        msg = email.message_from_bytes(email_body)
        parsed = parse_email_message(msg)
        parsed["id"] = message_id
        
        mail.logout()
        
        return {
            "success": True,
            "email": parsed
        }
        
    except Exception as e:
        return {"success": False, "error": f"Failed to read email: {str(e)}"}

async def send_email(
    from_email: str,
    password: str,
    smtp_server: str,
    to: str,
    subject: str,
    body: str
) -> dict[str, Any]:
    if not to:
        return {"success": False, "error": "No recipient (to) provided"}
    if not subject:
        return {"success": False, "error": "No subject provided"}
    if not body:
        return {"success": False, "error": "No body provided"}
    
    try:
        msg = MIMEMultipart()
        msg['From'] = from_email
        msg['To'] = to
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))
        
        provider = detect_provider(from_email)
        port = provider.get("smtp_port", 587)
        
        with smtplib.SMTP(smtp_server, port) as server:
            server.starttls()
            server.login(from_email, password)
            server.send_message(msg)
        
        return {
            "success": True,
            "message": f"Email sent to {to}",
            "to": to,
            "subject": subject
        }
        
    except smtplib.SMTPAuthenticationError:
        return {
            "success": False,
            "error": "Authentication failed. For Gmail, use an App Password."
        }
    except Exception as e:
        return {"success": False, "error": f"Failed to send email: {str(e)}"}

async def search_emails(
    email_address: str,
    password: str,
    imap_server: str,
    query: str,
    limit: int = 10
) -> dict[str, Any]:
    if not query:
        return {"success": False, "error": "No search query provided"}
    
    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(email_address, password)
        mail.select("INBOX")
        
        _, message_numbers = mail.search(None, f'(OR SUBJECT "{query}" BODY "{query}")')
        
        if not message_numbers[0]:
            mail.logout()
            return {
                "success": True,
                "email_count": 0,
                "emails": [],
                "message": f"No emails found matching '{query}'"
            }
        
        nums = message_numbers[0].split()
        latest_nums = nums[-limit:] if len(nums) > limit else nums
        latest_nums.reverse()
        
        emails = []
        for num in latest_nums:
            _, msg_data = mail.fetch(num, "(RFC822)")
            email_body = msg_data[0][1]
            msg = email.message_from_bytes(email_body)
            
            parsed = parse_email_message(msg)
            parsed["id"] = num.decode()
            emails.append(parsed)
        
        mail.logout()
        
        return {
            "success": True,
            "query": query,
            "email_count": len(emails),
            "emails": emails
        }
        
    except Exception as e:
        return {"success": False, "error": f"Search failed: {str(e)}"}

async def list_folders(
    email_address: str,
    password: str,
    imap_server: str
) -> dict[str, Any]:
    try:
        mail = imaplib.IMAP4_SSL(imap_server)
        mail.login(email_address, password)
        
        _, folders = mail.list()
        
        folder_names = []
        for folder in folders:
            if folder:
                parts = folder.decode().split(' "/" ')
                if len(parts) >= 2:
                    folder_names.append(parts[-1].strip('"'))
        
        mail.logout()
        
        return {
            "success": True,
            "folder_count": len(folder_names),
            "folders": folder_names
        }
        
    except Exception as e:
        return {"success": False, "error": f"Failed to list folders: {str(e)}"}