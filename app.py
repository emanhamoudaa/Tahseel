import os
import random
import smtplib
import requests
import hmac
import hashlib
import json
import socket
import urllib3.util.connection as urllib3_cn
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from flask import Flask, render_template, request, jsonify
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

def allowed_gai_family():
    """إجبار الاتصالات الصادرة على استخدام IPv4 لتفادي مشاكل IPv6 Network is unreachable"""
    return socket.AF_INET

urllib3_cn.allowed_gai_family = allowed_gai_family

app = Flask(__name__)

# إعدادات Supabase
SUPABASE_URL = os.environ.get("SUPABASE_URL", "YOUR_SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "YOUR_SUPABASE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# إعدادات إرسال الإيميل (MailerSend HTTPS API على Render + Gmail SMTP كبديل محلي)
MAILERSEND_API_KEY = os.environ.get("MAILERSEND_API_KEY", "").strip()
MAILERSEND_FROM_EMAIL = os.environ.get("MAILERSEND_FROM_EMAIL", "").strip()

SMTP_EMAIL = os.environ.get("SMTP_EMAIL", "your_email@gmail.com").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "your_16_char_app_password").strip()


def send_email_via_provider(to_email, subject, html_content):
    """إرسال الإيميل عبر MailerSend HTTPS API (يعمل على Render) أو SMTP محلياً"""
    if MAILERSEND_API_KEY and MAILERSEND_FROM_EMAIL:
        resp = requests.post(
            "https://api.mailersend.com/v1/email",
            headers={
                "Authorization": f"Bearer {MAILERSEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "from": {
                    "email": MAILERSEND_FROM_EMAIL,
                    "name": "SEDD Payment",
                },
                "to": [
                    {
                        "email": to_email,
                    }
                ],
                "subject": subject,
                "html": html_content,
            },
            timeout=15,
        )
        resp.raise_for_status()
        return

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=5) as server:
        server.login(SMTP_EMAIL, SMTP_PASSWORD)
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"SEDD Payment <{SMTP_EMAIL}>"
        msg["To"] = to_email
        msg.attach(MIMEText(html_content, "html", "utf-8"))
        server.sendmail(SMTP_EMAIL, to_email, msg.as_string())


def send_voucher_email(to_email, voucher_number, order_id, payment_link):
    """إرسال إيميل إذن الدفع المطابق للتصميم"""
    subject = f"SEDD Payment Voucher - {voucher_number}"
    html_content = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; padding: 20px; direction: rtl; text-align: right;">
      <div style="max-width: 600px; margin: auto; background: #ffffff; border: 1px solid #e0e0e0; padding: 25px;">
        <div style="border-bottom: 1px solid #eee; padding-bottom: 15px; margin-bottom: 20px; text-align: right;">
          <h2 style="margin: 0; color: #222; font-size: 20px;">حكومة الشارقة - دائرة التنمية الاقتصادية</h2>
          <p style="margin: 4px 0 0; color: #666; font-size: 13px;">Government of Sharjah - Economic Development Department</p>
        </div>
        <p style="font-size: 16px; color: #333; line-height: 1.8;">
          السلام عليكم ورحمة الله وبركاته<br>
          عميلنا العزيز,
        </p>
        <p style="font-size: 16px; color: #222; line-height: 1.8; margin: 20px 0;">
          إذن الدفع <strong>{voucher_number}</strong> تم إنشاءه لرقم المعاملة <strong>{order_id}</strong>.
        </p>
        <p style="margin: 25px 0;">
          <a href="{payment_link}" style="font-size: 17px; color: #555; text-decoration: underline; font-weight: bold;">
            الدفع الإلكتروني
          </a>
        </p>
        <div style="background-color: #e6e6e6; padding: 12px; text-align: center; font-size: 13px; color: #444; margin-top: 30px;">
          دائرة التنمية الاقتصادية بالشارقة - حكومة الشارقة<br>
          Powered by <span style="text-decoration: underline;">SEDD</span>.
        </div>
      </div>
    </body>
    </html>
    """
    send_email_via_provider(to_email, subject, html_content)


def send_confirmation_email(to_email, order_id, receipt_number, payment_method, total_amount, payer_name=""):
    """إرسال إيميل تأكيد إتمام الدفع للعميل"""
    if not to_email:
        return

    subject = f"تأكيد الدفع - إيصال رقم {receipt_number}"
    amount_text = f"{total_amount} درهم" if total_amount is not None else "تم السداد"

    html_content = f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; padding: 20px; direction: rtl; text-align: right;">
      <div style="max-width: 600px; margin: auto; background: #ffffff; border: 1px solid #e0e0e0; padding: 25px;">
        <div style="border-bottom: 1px solid #eee; padding-bottom: 15px; margin-bottom: 20px;">
          <h2 style="margin: 0; color: #007a5e; font-size: 20px;">تم تأكيد عملية الدفع بنجاح</h2>
          <p style="margin: 4px 0 0; color: #666; font-size: 13px;">نظام الدفع الرقمي - تحصيل (حكومة الشارقة)</p>
        </div>
        <p style="font-size: 15px; color: #333; line-height: 1.8;">
          السلام عليكم ورحمة الله وبركاته<br>
          {f"عميلنا العزيز ({payer_name})،" if payer_name else "عميلنا العزيز،"} تم استلام وسداد المعاملة بنجاح.
        </p>
        <table style="width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 14px;">
          <tr>
            <td style="padding: 8px; border: 1px solid #eee; background: #fafafa; font-weight: bold;">رقم أمر الدفع</td>
            <td style="padding: 8px; border: 1px solid #eee;">{order_id}</td>
          </tr>
          <tr>
            <td style="padding: 8px; border: 1px solid #eee; background: #fafafa; font-weight: bold;">رقم الإيصال</td>
            <td style="padding: 8px; border: 1px solid #eee;">{receipt_number}</td>
          </tr>
          <tr>
            <td style="padding: 8px; border: 1px solid #eee; background: #fafafa; font-weight: bold;">وسيلة الدفع</td>
            <td style="padding: 8px; border: 1px solid #eee;">{payment_method}</td>
          </tr>
          <tr>
            <td style="padding: 8px; border: 1px solid #eee; background: #fafafa; font-weight: bold;">المبلغ المدفوع</td>
            <td style="padding: 8px; border: 1px solid #eee;">{amount_text}</td>
          </tr>
        </table>
        <div style="background-color: #e6e6e6; padding: 12px; text-align: center; font-size: 12px; color: #444;">
          دائرة التنمية الاقتصادية بالشارقة - حكومة الشارقة
        </div>
      </div>
    </body>
    </html>
    """
    send_email_via_provider(to_email, subject, html_content)


@app.route("/")
@app.route("/CustomerPortal/payment/services")
@app.route("/CustomerPortal/payment/payment")
@app.route("/CustomerPortal/payment/paymentresult")
@app.route("/customerportal/payment/services")
@app.route("/customerportal/payment/payment")
@app.route("/customerportal/payment/paymentresult")
@app.route("/payment")
def portal():
    """عرض الواجهة الرئيسية أو تحميل بيانات معاملة محددة من الرابط"""
    order_id = request.args.get("order_id") or request.args.get("TP_OrderId") or request.args.get("Order_Id")
    tx_data = None

    if order_id:
        try:
            res = supabase.table("transactions").select("*").eq("order_id", str(order_id).strip()).execute()
            if res.data:
                tx_data = res.data[0]
        except Exception as db_err:
            print("Portal db error:", str(db_err))
            tx_data = None

    try:
        return render_template("index.html", tx_data=tx_data)
    except Exception as tpl_err:
        print("Portal template error:", str(tpl_err))
        return jsonify({"error": str(tpl_err)}), 500


@app.route("/api/transaction/<order_id>", methods=["GET"])
def get_transaction(order_id):
    """جلب بيانات وحالة المعاملة من قاعدة البيانات"""
    try:
        clean_order_id = str(order_id).strip()
        res = supabase.table("transactions").select("*").eq("order_id", clean_order_id).execute()
        if res.data:
            return jsonify({"transaction": res.data[0]}), 200
        return jsonify({"transaction": None}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/complete-payment", methods=["POST"])
def complete_payment():
    """تحديث حالة المعاملة في قاعدة البيانات وتوليد رقم الإيصال وإرسال إيميل التأكيد"""
    data = request.get_json(silent=True) or {}
    order_id = str(data.get("order_id", "")).strip()
    payment_method = data.get("payment_method", "حساب تحصيل")
    receipt_number = f"240105{random.randint(100000000, 999999999)}"

    if not order_id:
        return jsonify({"success": False, "error": "order_id is required"}), 400

    try:
        existing_res = supabase.table("transactions").select("*").eq("order_id", order_id).execute()
        tx = existing_res.data[0] if existing_res.data else {}

        supabase.table("transactions").update({
            "status": "paid",
            "receipt_number": receipt_number,
            "payment_method": payment_method,
            "paid_at": datetime.utcnow().isoformat()
        }).eq("order_id", order_id).execute()

        confirmation_sent = False
        email_error = None
        payer_email = tx.get("payer_email")

        if payer_email:
            try:
                send_confirmation_email(
                    to_email=payer_email,
                    order_id=order_id,
                    receipt_number=receipt_number,
                    payment_method=payment_method,
                    total_amount=tx.get("total_amount"),
                    payer_name=tx.get("payer_name", "")
                )
                confirmation_sent = True
            except Exception as mail_err:
                email_error = str(mail_err)
                print("Confirmation email error:", email_error)
        else:
            email_error = "payer_email is missing or empty in transactions row"
            print("Confirmation email skipped:", email_error)

        return jsonify({
            "success": True,
            "status": "paid",
            "order_id": order_id,
            "receipt_number": receipt_number,
            "confirmation_email_sent": confirmation_sent,
            "email_error": email_error
        }), 200
    except Exception as e:
        print("Complete payment error:", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/admin", methods=["GET", "POST"])
def admin_create_voucher():
    """لوحة لإصدار إذن دفع جديد وإرسال الإيميل مع جدول متابعة المعاملات"""
    message = ""
    generated_link = ""

    if request.method == "POST":
        payer_name = request.form.get("payer_name")
        payer_email = request.form.get("payer_email")
        service_name = request.form.get("service_name")
        amount = float(request.form.get("amount", 0))
        tax = float(request.form.get("tax", 0.50))
        total_amount = round(amount + tax, 2)

        voucher_number = f"300000{random.randint(100000, 999999)}"
        order_id = str(random.randint(2080000, 2099999))

        base_url = (os.environ.get("PUBLIC_BASE_URL") or request.host_url).rstrip("/")
        generated_link = f"{base_url}/CustomerPortal/payment/payment?TP_BranchId=1&TP_Language=ar-AE&order_id={order_id}"

        try:
            supabase.table("transactions").insert({
                "order_id": order_id,
                "voucher_number": voucher_number,
                "payer_name": payer_name,
                "payer_email": payer_email,
                "service_name": service_name,
                "amount": amount,
                "tax": tax,
                "total_amount": total_amount,
                "status": "pending",
            }).execute()
        except Exception as db_err:
            print("Supabase insert error:", str(db_err))

        try:
            send_voucher_email(payer_email, voucher_number, order_id, generated_link)
            message = f"تم إنشاء إذن الدفع ({voucher_number}) وحفظ المعاملة وإرسال الإيميل بنجاح إلى {payer_email}."
        except Exception as e:
            print("Voucher email error:", str(e))
            message = f"تم إنشاء إذن الدفع ({voucher_number}) وحفظ المعاملة في قاعدة البيانات بنجاح. (ملاحظة: تعذر إرسال الإيميل تلقائياً من السيرفر حالياً، يمكنكِ مشاركة رابط الدفع مباشرة)."

    transactions_list = []
    try:
        tx_res = supabase.table("transactions").select("*").order("created_at", desc=True).limit(30).execute()
        transactions_list = tx_res.data or []
    except Exception:
        try:
            tx_res = supabase.table("transactions").select("*").limit(30).execute()
            transactions_list = tx_res.data or []
        except Exception:
            transactions_list = []

    rows_html = ""
    for row in transactions_list:
        r_order_id = row.get("order_id", "")
        r_payer = row.get("payer_name", "-")
        r_service = row.get("service_name", "-")
        r_total = row.get("total_amount", "-")
        r_status = row.get("status", "pending")
        r_receipt = row.get("receipt_number") or "-"
        r_paid_at = str(row.get("paid_at") or "-")[:19]
        r_link = f"/CustomerPortal/payment/payment?TP_BranchId=1&TP_Language=ar-AE&order_id={r_order_id}"

        badge_style = (
            "background:#d1fae5;color:#065f46;"
            if r_status == "paid"
            else "background:#fef3c7;color:#92400e;"
        )
        status_label = "مدفوعة (paid)" if r_status == "paid" else "قيد الانتظار (pending)"

        rows_html += f"""
        <tr>
            <td>{r_order_id}</td>
            <td>{r_payer}</td>
            <td>{r_service}</td>
            <td>{r_total}</td>
            <td><span style="padding:3px 8px;border-radius:12px;font-size:12px;{badge_style}">{status_label}</span></td>
            <td>{r_receipt}</td>
            <td>{r_paid_at}</td>
            <td><a href="{r_link}" target="_blank">فتح الرابط</a></td>
        </tr>
        """

    if not rows_html:
        rows_html = '<tr><td colspan="8" style="text-align:center;color:#777;">لا توجد معاملات مسجلة حالياً</td></tr>'

    return f"""
    <!DOCTYPE html>
    <html lang="ar" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <title>إدارة أذونات الدفع والمتابعة - تحصيل</title>
        <style>
            body {{ font-family: Tahoma, Arial, sans-serif; background: #f4f6f9; padding: 30px; margin: 0; }}
            .container {{ max-width: 1100px; margin: auto; }}
            .box {{ max-width: 560px; margin: 0 auto 30px; background: #fff; padding: 28px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.08); }}
            input {{ width: 100%; padding: 10px; margin: 8px 0 16px; border: 1px solid #ccc; border-radius: 5px; box-sizing: border-box; }}
            button {{ width: 100%; padding: 12px; background: #26b893; color: #fff; border: none; border-radius: 5px; font-size: 15px; cursor: pointer; font-weight: bold; }}
            button:hover {{ background: #1fa381; }}
            .alert {{ background: #e8f8f5; border: 1px solid #26b893; padding: 12px; border-radius: 5px; margin-bottom: 15px; font-size: 14px; }}
            .table-card {{ background: #fff; padding: 22px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.08); overflow-x: auto; }}
            table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
            th, td {{ border: 1px solid #e5e7eb; padding: 10px; text-align: right; }}
            th {{ background: #f9fafb; color: #111827; }}
            a {{ color: #2563eb; text-decoration: none; font-weight: bold; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="box">
                <h2 style="margin-top:0; color:#2b303a;">إصدار إذن دفع جديد</h2>
                {f'<div class="alert">{message}<br><br><a href="{generated_link}" target="_blank">فتح رابط الدفع مباشرة</a></div>' if message else ''}
                <form method="POST">
                    <label>اسم العميل / الشركة:</label>
                    <input type="text" name="payer_name" value="التلال لتجارة المواد الزراعية ذ م م ش ش و - فرع 1" required>
                    <label>البريد الإلكتروني للعميل (لاستلام الإيميل):</label>
                    <input type="email" name="payer_email" placeholder="example@gmail.com" required>
                    <label>الخدمة الرئيسية:</label>
                    <input type="text" name="service_name" value="الخدمات الإلكترونية" required>
                    <label>القيمة (درهم):</label>
                    <input type="number" step="0.01" name="amount" value="270.00" required>
                    <label>الضريبة (درهم):</label>
                    <input type="number" step="0.01" name="tax" value="0.50" required>
                    <button type="submit">إنشاء إذن الدفع وإرسال الإيميل</button>
                </form>
            </div>

            <div class="table-card">
                <h3 style="margin-top:0; color:#2b303a;">سجل متابعة المعاملات</h3>
                <table>
                    <thead>
                        <tr>
                            <th>رقم أمر الدفع</th>
                            <th>اسم العميل</th>
                            <th>الخدمة</th>
                            <th>الإجمالي</th>
                            <th>الحالة</th>
                            <th>رقم الإيصال</th>
                            <th>تاريخ الدفع</th>
                            <th>الرابط</th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html}
                    </tbody>
                </table>
            </div>
        </div>
    </body>
    </html>
    """


PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
PAYPAL_MODE = os.environ.get("PAYPAL_MODE", "sandbox")

PAYPAL_BASE_URL = (
    "https://api-m.sandbox.paypal.com"
    if PAYPAL_MODE == "sandbox"
    else "https://api.paypal.com"
)


def get_paypal_access_token():
    """الحصول على رمز وصول مؤقت من PayPal API"""
    if not PAYPAL_CLIENT_ID or not PAYPAL_CLIENT_SECRET:
        raise ValueError("PAYPAL_CLIENT_ID أو PAYPAL_CLIENT_SECRET غير مضبوط في .env")

    resp = requests.post(
        f"{PAYPAL_BASE_URL}/v1/oauth2/token",
        auth=(PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET),
        data={"grant_type": "client_credentials"},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


@app.route("/api/paypal/create-order", methods=["POST"])
def paypal_create_order():
    """إنشاء طلب دفع في PayPal لمعاملة موجودة في Supabase"""
    data = request.get_json(silent=True) or {}
    order_id = str(data.get("order_id", "")).strip()
    currency = str(data.get("currency", "USD")).strip().upper()

    if not order_id:
        return jsonify({"success": False, "error": "order_id is required"}), 400

    try:
        res = supabase.table("transactions").select("*").eq("order_id", order_id).execute()
        if not res.data:
            return jsonify({"success": False, "error": "Transaction not found"}), 404

        tx = res.data[0]
        if tx.get("status") == "paid":
            return jsonify({"success": False, "error": "Transaction already paid"}), 400

        amount_raw = tx.get("total_amount") if tx.get("total_amount") is not None else tx.get("amount", 10.00)
        amount_value = f"{float(amount_raw):.2f}"

        token = get_paypal_access_token()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }
        payload = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "reference_id": order_id,
                    "custom_id": order_id,
                    "amount": {
                        "currency_code": currency,
                        "value": amount_value,
                    },
                }
            ],
        }

        pp_resp = requests.post(
            f"{PAYPAL_BASE_URL}/v2/checkout/orders",
            json=payload,
            headers=headers,
            timeout=15,
        )
        pp_resp.raise_for_status()
        pp_data = pp_resp.json()

        approve_url = next(
            (link["href"] for link in pp_data.get("links", []) if link.get("rel") == "approve"),
            None,
        )

        return jsonify({
            "success": True,
            "order_id": order_id,
            "paypal_order_id": pp_data.get("id"),
            "approve_url": approve_url,
        }), 200
    except Exception as e:
        print("PayPal create order error:", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/paypal/capture-order", methods=["POST"])
def paypal_capture_order():
    """تأكيد الدفع في PayPal وتحديث حالة المعاملة في Supabase وإرسال إيميل التأكيد"""
    data = request.get_json(silent=True) or {}
    paypal_order_id = str(data.get("paypal_order_id", "")).strip()
    order_id = str(data.get("order_id", "")).strip()

    if not paypal_order_id or not order_id:
        return jsonify({"success": False, "error": "paypal_order_id and order_id are required"}), 400

    try:
        token = get_paypal_access_token()
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        }
        cap_resp = requests.post(
            f"{PAYPAL_BASE_URL}/v2/checkout/orders/{paypal_order_id}/capture",
            headers=headers,
            timeout=15,
        )
        cap_resp.raise_for_status()
        cap_data = cap_resp.json()

        if cap_data.get("status") != "COMPLETED":
            return jsonify({"success": False, "error": "Payment not completed on PayPal"}), 400

        existing_res = supabase.table("transactions").select("*").eq("order_id", order_id).execute()
        tx = existing_res.data[0] if existing_res.data else {}
        receipt_number = f"240105{random.randint(100000000, 999999999)}"
        payment_method = "PayPal"

        supabase.table("transactions").update({
            "status": "paid",
            "receipt_number": receipt_number,
            "payment_method": payment_method,
            "paid_at": datetime.utcnow().isoformat(),
        }).eq("order_id", order_id).execute()

        confirmation_sent = False
        payer_email = tx.get("payer_email")
        if payer_email:
            try:
                send_confirmation_email(
                    to_email=payer_email,
                    order_id=order_id,
                    receipt_number=receipt_number,
                    payment_method=payment_method,
                    total_amount=tx.get("total_amount"),
                    payer_name=tx.get("payer_name", ""),
                )
                confirmation_sent = True
            except Exception as mail_err:
                print("Confirmation email error:", str(mail_err))

        return jsonify({
            "success": True,
            "status": "paid",
            "order_id": order_id,
            "paypal_order_id": paypal_order_id,
            "receipt_number": receipt_number,
            "confirmation_email_sent": confirmation_sent,
        }), 200
    except Exception as e:
        print("PayPal capture order error:", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


NOWPAYMENTS_API_KEY = os.environ.get("NOWPAYMENTS_API_KEY", "")
NOWPAYMENTS_IPN_SECRET = os.environ.get("NOWPAYMENTS_IPN_SECRET", "")
NOWPAYMENTS_MODE = os.environ.get("NOWPAYMENTS_MODE", "sandbox")
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://127.0.0.1:5000").rstrip("/")

NOWPAYMENTS_BASE_URL = (
    "https://api-sandbox.nowpayments.io/v1"
    if NOWPAYMENTS_MODE == "sandbox"
    else "https://api.nowpayments.io/v1"
)


@app.route("/api/crypto/create-invoice", methods=["POST"])
def crypto_create_invoice():
    data = request.get_json(silent=True) or {}
    order_id = str(data.get("order_id", "")).strip()
    price_currency = str(data.get("price_currency", "usd")).strip().lower()
    pay_currency = str(data.get("pay_currency", "usdttrc20")).strip().lower()

    if not order_id:
        return jsonify({"success": False, "error": "order_id is required"}), 400
    if not NOWPAYMENTS_API_KEY:
        return jsonify({"success": False, "error": "NOWPAYMENTS_API_KEY is not configured"}), 500

    try:
        res = supabase.table("transactions").select("*").eq("order_id", order_id).execute()
        if not res.data:
            return jsonify({"success": False, "error": "Transaction not found"}), 404

        tx = res.data[0]
        if tx.get("status") == "paid":
            return jsonify({"success": False, "error": "Transaction already paid"}), 400

        amount_raw = tx.get("total_amount") if tx.get("total_amount") is not None else tx.get("amount", 10.0)
        price_amount = float(amount_raw)

        headers = {
            "x-api-key": NOWPAYMENTS_API_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "price_amount": price_amount,
            "price_currency": price_currency,
            "pay_currency": pay_currency,
            "order_id": order_id,
            "order_description": f"Payment for Order #{order_id}",
            "ipn_callback_url": f"{PUBLIC_BASE_URL}/api/crypto/ipn-webhook",
            "success_url": f"{PUBLIC_BASE_URL}/CustomerPortal/payment/payment?Order_Id={order_id}&crypto_status=success",
            "cancel_url": f"{PUBLIC_BASE_URL}/CustomerPortal/payment/payment?Order_Id={order_id}&crypto_status=cancelled",
        }

        np_resp = requests.post(
            f"{NOWPAYMENTS_BASE_URL}/invoice",
            json=payload,
            headers=headers,
            timeout=15,
        )
        np_resp.raise_for_status()
        np_data = np_resp.json()

        return jsonify({
            "success": True,
            "order_id": order_id,
            "invoice_id": np_data.get("id"),
            "invoice_url": np_data.get("invoice_url"),
        }), 200
    except Exception as e:
        print("NOWPayments create invoice error:", str(e))
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/crypto/ipn-webhook", methods=["POST"])
def crypto_ipn_webhook():
    signature = request.headers.get("x-nowpayments-sig", "")
    payload = request.get_json(silent=True) or {}

    if NOWPAYMENTS_IPN_SECRET:
        if not signature:
            return jsonify({"success": False, "error": "Missing IPN signature"}), 401
        sorted_payload = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        expected_sig = hmac.new(
            NOWPAYMENTS_IPN_SECRET.encode("utf-8"),
            sorted_payload.encode("utf-8"),
            hashlib.sha512,
        ).hexdigest()
        if not hmac.compare_digest(expected_sig, signature):
            return jsonify({"success": False, "error": "Invalid IPN signature"}), 401

    payment_status = str(payload.get("payment_status", "")).lower()
    order_id = str(payload.get("order_id", "")).strip()

    if payment_status in ("finished", "confirmed") and order_id:
        try:
            existing_res = supabase.table("transactions").select("*").eq("order_id", order_id).execute()
            if existing_res.data:
                tx = existing_res.data[0]
                if tx.get("status") != "paid":
                    receipt_number = f"240105{random.randint(100000000, 999999999)}"
                    payment_method = f"Crypto ({payload.get('pay_currency', 'USDT').upper()})"

                    supabase.table("transactions").update({
                        "status": "paid",
                        "receipt_number": receipt_number,
                        "payment_method": payment_method,
                        "paid_at": datetime.utcnow().isoformat(),
                    }).eq("order_id", order_id).execute()

                    payer_email = tx.get("payer_email")
                    if payer_email:
                        try:
                            send_confirmation_email(
                                to_email=payer_email,
                                order_id=order_id,
                                receipt_number=receipt_number,
                                payment_method=payment_method,
                                total_amount=tx.get("total_amount"),
                                payer_name=tx.get("payer_name", ""),
                            )
                        except Exception as mail_err:
                            print("Confirmation email error:", str(mail_err))
        except Exception as e:
            print("IPN processing error:", str(e))
            return jsonify({"success": False, "error": str(e)}), 500

    return jsonify({"received": True, "status": payment_status}), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000)
