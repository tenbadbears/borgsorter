# app.py
import re
import dns.resolver
from concurrent.futures import ThreadPoolExecutor
import streamlit as st
import pandas as pd
import io
import zipfile
import datetime

# --- Config ---
EMAIL_REGEX = r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$'

ROLE_WORDS = [
    "support","admin","info","sales","help",
    "billing","newsletter","noreply","no-reply",
    "mailer","bounce"
]

DISPOSABLE_DOMAINS = [
    "mailinator.com","10minutemail.com","tempmail.com","yopmail.com"
]

YAHOO_AOL_DOMAINS = [
    "yahoo.com","ymail.com","rocketmail.com","aol.com"
]

PROVIDER_PATTERNS = {
    "google_workspace":["google.com"],
    "microsoft365":["outlook.com","protection.outlook.com"],
    "mimecast":["mimecast.com"],
    "proofpoint":["pphosted.com"],
    "godaddy":["secureserver.net"]
}

# --- Initialize results dict ---
results = {
    "google_workspace":[],
    "microsoft365":[],
    "mimecast":[],
    "proofpoint":[],
    "godaddy":[],
    "yahoo_aol":[],
    "other":[],
    "invalid":[],
    "role_accounts":[],
    "disposable":[],
    "invalid_domains":[]
}

# --- Helper Functions ---
def valid_email(email):
    return re.match(EMAIL_REGEX,email)

def is_role(email):
    name=email.split("@")[0].lower()
    return any(word in name for word in ROLE_WORDS)

def lookup_mx(domain):
    try:
        answers=dns.resolver.resolve(domain,'MX')
        return [str(r.exchange) for r in answers]
    except:
        return []

def detect_provider(mx_records):
    mx_string=" ".join(mx_records).lower()
    for provider,patterns in PROVIDER_PATTERNS.items():
        for p in patterns:
            if p in mx_string:
                return provider
    return "other"

def process_email(email):
    email=email.strip().lower()
    if not email: return
    if not valid_email(email):
        results["invalid"].append(email)
        return
    if is_role(email):
        results["role_accounts"].append(email)
        return
    domain=email.split("@")[1]
    if domain in DISPOSABLE_DOMAINS:
        results["disposable"].append(email)
        return
    if domain in YAHOO_AOL_DOMAINS:
        results["yahoo_aol"].append(email)
        return
    mx_records=lookup_mx(domain)
    if not mx_records:
        results["invalid_domains"].append(email)
        return
    provider=detect_provider(mx_records)
    if provider in results:
        results[provider].append(email)
    else:
        results["other"].append(email)

def load_emails(file):
    raw = file.read().decode("utf-8")
    emails = re.split(r'[,\s;]+', raw)
    return list(set([e.strip() for e in emails if e.strip()]))

def create_zip_download(results_dict):
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "a", zipfile.ZIP_DEFLATED, False) as zf:
        for key, emails in results_dict.items():
            if emails:
                content = "\n".join(emails)
                zf.writestr(f"{key}.txt", content)
    zip_buffer.seek(0)
    return zip_buffer

# --- Streamlit UI ---
st.set_page_config(page_title="📧 Email Sorter", layout="centered")
st.title("📧 Advanced Email Sorter & Verifier")
st.write("Upload a leads.txt file. The tool will classify, clean, and sort emails by provider.")

uploaded_file = st.file_uploader("Select your leads.txt", type=["txt"])

if uploaded_file is not None:
    emails = load_emails(uploaded_file)
    st.write(f"Total emails loaded: {len(emails)}")
    
    progress_text = st.empty()
    counts_text = st.empty()
    
    threads = 50
    batch_size = 10
    total = len(emails)
    
    # Process emails in batches and show live progress
    for i in range(0, total, batch_size):
        batch = emails[i:i+batch_size]
        with ThreadPoolExecutor(max_workers=threads) as executor:
            list(executor.map(process_email, batch))
        progress_text.text(f"Progress: {min((i+batch_size)/total*100,100):.1f}%")
        counts_text.text({k: len(v) for k,v in results.items() if len(v)>0})
    
    st.success("✅ Processing finished!")
    
    # Show counts table
    df_counts = pd.DataFrame([(k,len(v)) for k,v in results.items()], columns=["Provider / Category","Count"])
    st.table(df_counts)
    
    # Create download button
    zip_file = create_zip_download(results)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    st.download_button(
        label="📥 Download All Results (ZIP)",
        data=zip_file,
        file_name=f"email_results_{timestamp}.zip",
        mime="application/zip"
    )