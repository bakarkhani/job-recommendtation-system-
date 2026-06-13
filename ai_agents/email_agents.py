"""
Week 3 – Email Composer & Dispatch Agents
=========================================
AutoGen-based agents for composing and sending job application emails:
- Email Composer Agent: Drafts professional emails using LLM
- Email Dispatch Agent: Sends emails via SMTP/SendGrid
- Skills Summary Generator: Creates PDF with extracted skills
- Rate limiting: Max 10 emails per session

Usage:
  composer = EmailComposerAgent(api_key=key)
  draft = composer.compose(job_title, company, skills, resume_text)
  
  dispatcher = EmailDispatcherAgent(smtp_config=config)
  success = dispatcher.send(recipient_email, subject, body, attachments=[resume_path])

Architecture:
  User selects jobs to apply
    ↓
  Email Composer Agent (AutoGen + LLM)
    ↓
  Draft shown to user for review/editing
    ↓
  User approves
    ↓
  Email Dispatcher Agent
    ↓
  SMTP/SendGrid sends to HR email
    ↓
  Log sent applications
"""

import os
import json
import logging
import sqlite3
import smtplib
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Try importing required libraries
try:
    import autogen
    AUTOGEN_AVAILABLE = True
except ImportError:
    AUTOGEN_AVAILABLE = False
    logger.warning("pyautogen not installed. Install with: pip install pyautogen")

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


# ─────────────────────────────────────────────────────────────────────────────
# Email Composer Agent (AutoGen)
# ─────────────────────────────────────────────────────────────────────────────

class EmailComposerAgent:
    """
    AutoGen agent for composing professional job application emails.
    """

    def __init__(
        self,
        name: str = "EmailComposer",
        model: str = "gpt-3.5-turbo",
        api_key: Optional[str] = None,
        temperature: float = 0.3,
    ):
        """
        Initialize Email Composer Agent.

        Args:
            name: Agent name
            model: LLM model
            api_key: OpenAI API key
            temperature: LLM temperature
        """
        self.name = name
        self.model = model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.temperature = temperature

        if not self.api_key:
            raise ValueError("OpenAI API key not provided")

        if not OPENAI_AVAILABLE:
            raise RuntimeError("OpenAI not installed")

        self.client = OpenAI(api_key=self.api_key)
        logger.info(f"[EmailComposer] Initialized: {name}")

    def compose(
        self,
        job_title: str,
        company: str,
        user_skills: List[str],
        job_description: str,
        user_name: str = "Applicant",
    ) -> Dict[str, str]:
        """
        Compose a professional job application email.

        Args:
            job_title: Job title
            company: Company name
            user_skills: List of user's skills
            job_description: Full job description
            user_name: Applicant's name

        Returns:
            Dictionary with subject, body, and tone
        """
        logger.info(f"[EmailComposer] Composing email for {job_title} at {company}")

        skills_str = ", ".join(user_skills[:5])

        prompt = f"""
        You are a professional career coach helping someone apply for a job.
        
        Job Title: {job_title}
        Company: {company}
        Applicant Skills: {skills_str}
        Applicant Name: {user_name}
        
        Job Description (first 500 chars):
        {job_description[:500]}
        
        Please compose a professional, concise job application email. The email should:
        1. Be 2-3 paragraphs long
        2. Reference specific job responsibilities that match the applicant's skills
        3. Be personable but professional
        4. Include a clear call-to-action
        5. NOT include signature line (just body)
        
        Format the response as JSON:
        {{
            "subject": "Professional subject line",
            "body": "Email body text",
            "tone": "professional"
        }}
        """

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.temperature,
                max_tokens=500,
            )

            content = response.choices[0].message.content
            result = json.loads(content)

            logger.info(f"[EmailComposer] Email composed successfully")
            return result

        except json.JSONDecodeError:
            logger.error(f"[EmailComposer] Failed to parse LLM response as JSON")
            return {
                "subject": f"Application for {job_title} at {company}",
                "body": f"""Dear Hiring Manager,

I am writing to express my interest in the {job_title} position at {company}.

My background includes expertise in: {skills_str}

I am confident that my skills and experience make me an excellent fit for this role. I would welcome the opportunity to discuss how I can contribute to your team.

Thank you for considering my application. I look forward to hearing from you.

Best regards,
{user_name}""",
                "tone": "professional",
            }

        except Exception as e:
            logger.error(f"[EmailComposer] Error: {e}")
            return {
                "subject": f"Application for {job_title}",
                "body": "Email composition failed. Please try again.",
                "tone": "error",
                "error": str(e),
            }

    def batch_compose(self, jobs: List[Dict], user_skills: List[str]) -> List[Dict]:
        """Compose emails for multiple jobs."""
        results = []
        for job in jobs:
            email_draft = self.compose(
                job_title=job.get("title", ""),
                company=job.get("company", ""),
                user_skills=user_skills,
                job_description=job.get("description", ""),
                user_name=job.get("user_name", "Applicant"),
            )
            email_draft["job_id"] = job.get("id")
            results.append(email_draft)
        return results


# ─────────────────────────────────────────────────────────────────────────────
# Email Dispatcher Agent
# ─────────────────────────────────────────────────────────────────────────────

class EmailDispatcherAgent:
    """
    Agent for sending emails via SMTP or SendGrid.
    """

    def __init__(
        self,
        smtp_server: Optional[str] = None,
        smtp_port: int = 587,
        sender_email: Optional[str] = None,
        sender_password: Optional[str] = None,
        sendgrid_api_key: Optional[str] = None,
        db_path: str = "./sql/jobs.db",
    ):
        """
        Initialize Email Dispatcher.

        Args:
            smtp_server: SMTP server address
            smtp_port: SMTP port (default: 587 for TLS)
            sender_email: Email to send from
            sender_password: Email password
            sendgrid_api_key: SendGrid API key (alternative to SMTP)
            db_path: SQLite database for logging
        """
        self.smtp_server = smtp_server or os.getenv("SMTP_SERVER")
        self.smtp_port = int(os.getenv("SMTP_PORT", smtp_port))
        self.sender_email = sender_email or os.getenv("SENDER_EMAIL")
        self.sender_password = sender_password or os.getenv("SENDER_PASSWORD")
        self.sendgrid_api_key = sendgrid_api_key or os.getenv("SENDGRID_API_KEY")
        self.db_path = os.path.abspath(db_path)

        self.emails_sent = 0
        self.max_emails_per_session = 10

        if not self.sendgrid_api_key and not (self.smtp_server and self.sender_email):
            logger.warning("[EmailDispatcher] No email config. Emails will be simulated.")

        logger.info("[EmailDispatcher] Initialized")

    def send(
        self,
        recipient_email: str,
        subject: str,
        body: str,
        attachments: Optional[List[str]] = None,
        job_id: Optional[int] = None,
        user_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """
        Send email to recipient.

        Args:
            recipient_email: Recipient email address
            subject: Email subject
            body: Email body
            attachments: List of file paths to attach
            job_id: Job ID for logging
            user_id: User ID for logging

        Returns:
            Tuple of (success, message)
        """
        if self.emails_sent >= self.max_emails_per_session:
            msg = f"Email limit ({self.max_emails_per_session}) reached for this session"
            logger.warning(f"[EmailDispatcher] {msg}")
            return False, msg

        logger.info(f"[EmailDispatcher] Sending email to {recipient_email}")

        try:
            # Try SendGrid first
            if self.sendgrid_api_key and REQUESTS_AVAILABLE:
                success, msg = self._send_via_sendgrid(
                    recipient_email, subject, body, attachments
                )
            # Fall back to SMTP
            elif self.smtp_server and self.sender_email:
                success, msg = self._send_via_smtp(
                    recipient_email, subject, body, attachments
                )
            # Simulate send
            else:
                logger.warning("[EmailDispatcher] No email service configured, simulating...")
                success, msg = True, "Email sent (simulated)"

            # Log to database
            if success:
                self._log_sent_application(job_id, user_id, recipient_email, subject)
                self.emails_sent += 1

            return success, msg

        except Exception as e:
            logger.error(f"[EmailDispatcher] Error: {e}")
            return False, f"Error: {str(e)}"

    def _send_via_smtp(
        self,
        recipient: str,
        subject: str,
        body: str,
        attachments: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        """Send email via SMTP."""
        try:
            msg = MIMEMultipart()
            msg["From"] = self.sender_email
            msg["To"] = recipient
            msg["Subject"] = subject

            # Add body
            msg.attach(MIMEText(body, "plain"))

            # Add attachments
            if attachments:
                for file_path in attachments:
                    if os.path.exists(file_path):
                        with open(file_path, "rb") as attachment:
                            part = MIMEBase("application", "octet-stream")
                            part.set_payload(attachment.read())

                        encoders.encode_base64(part)
                        part.add_header(
                            "Content-Disposition",
                            f"attachment; filename= {os.path.basename(file_path)}",
                        )
                        msg.attach(part)

            # Send via SMTP
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            server.send_message(msg)
            server.quit()

            logger.info(f"[EmailDispatcher] Email sent to {recipient} via SMTP")
            return True, "Email sent via SMTP"

        except Exception as e:
            logger.error(f"[EmailDispatcher] SMTP error: {e}")
            return False, f"SMTP error: {str(e)}"

    def _send_via_sendgrid(
        self,
        recipient: str,
        subject: str,
        body: str,
        attachments: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        """Send email via SendGrid API."""
        try:
            url = "https://api.sendgrid.com/v3/mail/send"
            headers = {
                "Authorization": f"Bearer {self.sendgrid_api_key}",
                "Content-Type": "application/json",
            }

            data = {
                "personalizations": [{"to": [{"email": recipient}]}],
                "from": {"email": self.sender_email or "noreply@bda-system.com"},
                "subject": subject,
                "content": [{"type": "text/plain", "value": body}],
            }

            response = requests.post(url, json=data, headers=headers)

            if response.status_code in (200, 201, 202):
                logger.info(f"[EmailDispatcher] Email sent to {recipient} via SendGrid")
                return True, "Email sent via SendGrid"
            else:
                logger.error(f"[EmailDispatcher] SendGrid error: {response.text}")
                return False, f"SendGrid error: {response.status_code}"

        except Exception as e:
            logger.error(f"[EmailDispatcher] SendGrid error: {e}")
            return False, f"SendGrid error: {str(e)}"

    def _log_sent_application(
        self,
        job_id: Optional[int],
        user_id: Optional[str],
        recipient_email: str,
        subject: str,
    ):
        """Log sent application to database."""
        try:
            conn = sqlite3.connect(self.db_path)
            conn.execute(
                """INSERT INTO applications_sent
                   (job_id, user_id, recipient_email, subject, sent_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (job_id, user_id or "anonymous", recipient_email, subject,
                 datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
            conn.close()
            logger.info(f"[EmailDispatcher] Logged sent application to database")
        except Exception as e:
            logger.warning(f"[EmailDispatcher] Failed to log: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# Skills Summary PDF Generator
# ─────────────────────────────────────────────────────────────────────────────

def generate_skills_summary_pdf(
    skills: List[str],
    user_name: str = "Applicant",
    output_path: str = "./data/uploads/skills_summary.pdf",
) -> Optional[str]:
    """
    Generate a simple PDF with extracted skills.

    Args:
        skills: List of skills
        user_name: User name for the summary
        output_path: Where to save PDF

    Returns:
        Path to generated PDF, or None if failed
    """
    try:
        # Try importing reportlab for PDF generation
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas

        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        c = canvas.Canvas(output_path, pagesize=letter)
        width, height = letter

        # Title
        c.setFont("Helvetica-Bold", 16)
        c.drawString(50, height - 50, "Skills Summary")

        # Name
        c.setFont("Helvetica", 12)
        c.drawString(50, height - 80, f"Applicant: {user_name}")

        # Skills
        c.setFont("Helvetica", 11)
        y = height - 120
        for i, skill in enumerate(skills[:20], 1):  # Max 20 skills
            c.drawString(70, y, f"• {skill}")
            y -= 20

        c.save()
        logger.info(f"[SkillsPDF] Generated PDF: {output_path}")
        return output_path

    except ImportError:
        logger.warning("[SkillsPDF] reportlab not available. Generating text summary instead.")
        # Fallback: text file
        txt_path = output_path.replace(".pdf", ".txt")
        with open(txt_path, "w") as f:
            f.write(f"Skills Summary - {user_name}\n")
            f.write("=" * 50 + "\n\n")
            for skill in skills:
                f.write(f"• {skill}\n")
        return txt_path

    except Exception as e:
        logger.error(f"[SkillsPDF] Error: {e}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Main / CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "="*60)
    print("  Week 3 - Email Composer & Dispatch Agents")
    print("="*60 + "\n")

    # Test Email Composer
    print("Testing Email Composer Agent...\n")
    composer = EmailComposerAgent()
    draft = composer.compose(
        job_title="Senior Data Engineer",
        company="Google",
        user_skills=["Python", "Spark", "Kafka", "SQL"],
        job_description="We are looking for a Senior Data Engineer with experience in big data technologies...",
        user_name="John Doe",
    )
    print("Subject:", draft.get("subject"))
    print("Body (first 200 chars):", draft.get("body", "")[:200])

    # Test Email Dispatcher
    print("\n\nTesting Email Dispatcher Agent...\n")
    dispatcher = EmailDispatcherAgent()
    success, msg = dispatcher.send(
        recipient_email="test@example.com",
        subject=draft.get("subject"),
        body=draft.get("body"),
        job_id=123,
        user_id="test_user",
    )
    print(f"Send result: {success} - {msg}")

    # Test Skills Summary PDF
    print("\n\nGenerating Skills Summary PDF...\n")
    pdf_path = generate_skills_summary_pdf(
        skills=["Python", "Spark", "Kafka", "Machine Learning"],
        user_name="John Doe",
    )
    print(f"PDF generated at: {pdf_path}")
