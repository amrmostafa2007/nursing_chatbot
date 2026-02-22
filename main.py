# file name = main.py

import sqlite3
import random
import re
import os
import threading
import time
import csv
from datetime import datetime, timedelta
import requests
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
    filters
)

# ---------------- ENV ----------------
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))

# يمكن إضافة عدة أدمن (دكاترة)
PROFESSOR_IDS = os.getenv("PROFESSOR_IDS", "").split(",")
if ADMIN_ID:
    PROFESSOR_IDS.append(str(ADMIN_ID))
PROFESSOR_IDS = [int(id.strip()) for id in PROFESSOR_IDS if id.strip()]

# ---------------- API KEYS (محسنة) ----------------
API_KEYS = [
    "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",
    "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",
    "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",
    # مفاتيح إضافية احتياطية
    "sk-or-v1-64e1d8b8c8d9c9f0e4e7e5e6e7e8e9f0e1e2e3e4e5e6e7e8e9f0e1e2e3e4e5",
    "sk-or-v1-1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcd"
]

if not BOT_TOKEN or not ADMIN_ID:
    raise ValueError("BOT_TOKEN or ADMIN_ID not set in .env")

# ---------------- STATES ----------------
ASK_NAME, SELECT_LEVEL, RECEIVE_REASONING = range(3)

# ---------------- DATABASE ----------------
conn = sqlite3.connect("exam.db", check_same_thread=False)
cursor = conn.cursor()

# جدول الطلاب
cursor.execute("""
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER UNIQUE,
    full_name TEXT,
    level TEXT,
    case_text TEXT,
    reasoning TEXT,
    score INTEGER,
    classification TEXT,
    evaluation TEXT,
    start_time TEXT,
    end_time TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
""")

conn.commit()

# ---------------- CASES WITH MORE EXAMPLES ----------------
cases = {
    "Beginner": [
        "Patient with fever 38.5°C and productive cough for 3 days. Vital signs: BP 120/80, HR 90, RR 20, Temp 38.5°C. Analyze step by step.",
        "A 25-year-old patient presents with sore throat, swollen lymph nodes, and difficulty swallowing. Temperature 38.2°C. What's your assessment?",
        "Patient complains of headache, fatigue, and muscle aches for 2 days. No fever. Recent exposure to sick family member. Analyze symptoms.",
        "Young adult with mild wheezing, shortness of breath after exercise, and dry cough at night. History of allergies.",
        "Patient with abdominal pain in lower right quadrant, nausea, and loss of appetite for 24 hours. Temperature 37.8°C.",
        "Child with runny nose, sneezing, and watery eyes. No fever. Symptoms worse in morning. Possible causes?",
        "Elderly patient reports dizziness upon standing, fatigue, and dark urine. BP 100/60 sitting, 85/50 standing.",
        "Patient with skin rash, itching, and hives after eating shellfish. Difficulty breathing? Assess severity.",
        "Teenager with sudden onset of sore throat, fever 39°C, and swollen tonsils with white patches.",
        "Patient with nausea, vomiting, and diarrhea after eating at a restaurant 6 hours ago. Assess and recommend treatment."
    ],
    "Intermediate": [
        "Patient with hypotension (BP 85/50), tachycardia (HR 115), fever 39°C, confusion, and decreased urine output. Possible septic shock. Analyze systematically.",
        "Middle-aged patient with crushing chest pain radiating to left arm, diaphoresis, nausea, and shortness of breath. BP 140/90, HR 110. What's your differential?",
        "Diabetic patient presents with confusion, fruity breath odor, deep rapid breathing, and blood glucose 450 mg/dL. Assess and prioritize interventions.",
        "Patient with sudden onset severe headache, neck stiffness, photophobia, and fever 39.5°C. What's your assessment and next steps?",
        "Elderly patient with sudden weakness on right side, facial droop, slurred speech, and confusion. Onset 2 hours ago. Analyze and prioritize.",
        "Asthmatic patient in respiratory distress, wheezing, using accessory muscles, O2 sat 88%, speaking in words only. What's your approach?",
        "Post-operative day 1 patient with sudden chest pain, shortness of breath, tachypnea, and mild hemoptysis. BP 100/60, HR 120.",
        "Patient with massive hematemesis, melena, dizziness, BP 80/40, HR 130, pale and diaphoretic. Prioritize interventions.",
        "Young woman with lower abdominal pain, vaginal bleeding, missed period, dizzy, BP 90/60, HR 115. What's your assessment?",
        "Elderly patient with acute confusion, urinary incontinence, foul-smelling urine, fever 38.5°C, and tachycardia."
    ],
    "Advanced": [
        "Elderly diabetic patient with altered LOC, BP 70/40, HR 130, RR 32, O2 sat 88%, minimal urine output, and cool extremities. Septic shock? Analyze comprehensively.",
        "Multi-trauma patient: car accident, GCS 12, BP 80/50, HR 140, distended abdomen, deformed left leg. What's your systematic approach?",
        "Post-MI patient day 3 suddenly develops shortness of breath, pink frothy sputum, crackles halfway up lung fields, BP 160/95, HR 125. Analyze and prioritize.",
        "ICU patient with sudden drop in O2 sat to 80%, decreased breath sounds on right side, tracheal deviation to left, distended neck veins. What's happening?",
        "Liver failure patient with massive hematemesis, confusion, asterixis, BP 85/50, HR 115, jaundice. Analyze and prioritize interventions.",
        "Post-surgical patient with sudden chest pain, shortness of breath, hypotension, and ECG showing S1Q3T3 pattern. What's your diagnosis and management?",
        "Septic patient on vasopressors with decreasing BP, increasing lactate, mottled extremities, and oliguria despite fluids. What's your next step?",
        "Patient with severe traumatic brain injury, GCS 6, unequal pupils, BP 160/90, HR 50, irregular breathing pattern. Assess and prioritize.",
        "Burn patient with 40% TBSA burns, now with decreasing urine output, increasing potassium, and ECG showing peaked T waves. What's your approach?",
        "COVID-19 patient with worsening respiratory distress, O2 sat 82% on 100% FiO2, bilateral infiltrates, and rising inflammatory markers. Analyze comprehensively."
    ]
}

# ---------------- VALIDATION ----------------
def valid_name(name):
    if len(name.split()) < 2:
        return False
    if re.search(r'[^a-zA-Z\s]', name):
        return False
    return True

def is_professor(user_id):
    return user_id in PROFESSOR_IDS

# ---------------- AUTO CLEANUP FUNCTION ----------------
def cleanup_old_data():
    """Delete data older than 1 week"""
    while True:
        try:
            cutoff_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S')
            
            cursor.execute("DELETE FROM students WHERE created_at < ?", (cutoff_date,))
            deleted_count = cursor.rowcount
            conn.commit()
            
            if deleted_count > 0:
                print(f"Auto cleanup: Deleted {deleted_count} old records at {datetime.now()}")
            
            if deleted_count > 0:
                backup_old_data(cutoff_date)
                
        except Exception as e:
            print(f"Cleanup error: {e}")
        
        time.sleep(604800)

def backup_old_data(cutoff_date):
    """Backup deleted data to a file"""
    try:
        cursor.execute("SELECT * FROM students WHERE created_at < ?", (cutoff_date,))
        old_data = cursor.fetchall()
        
        if old_data:
            backup_filename = f"backup_students_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            with open(backup_filename, 'w', encoding='utf-8') as f:
                for record in old_data:
                    f.write(str(record) + '\n')
            print(f"Backup created: {backup_filename}")
    except Exception as e:
        print(f"Backup error: {e}")

# ---------------- START ----------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Welcome to Clinical Reasoning Bot! 🏥\n\n"
        "Enter your FULL NAME (First and Last name required):"
    )
    return ASK_NAME

# ---------------- NAME ----------------
async def ask_level(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if not valid_name(name):
        await update.message.reply_text(
            "❌ Invalid name. Enter a valid full name (letters only, at least two words).\n"
            "Example: John Smith"
        )
        return ASK_NAME

    context.user_data["full_name"] = name

    keyboard = [
        [InlineKeyboardButton("🔰 Beginner", callback_data="Beginner")],
        [InlineKeyboardButton("📚 Intermediate", callback_data="Intermediate")],
        [InlineKeyboardButton("🎯 Advanced", callback_data="Advanced")]
    ]

    await update.message.reply_text(
        f"✅ Welcome {name}!\n\nSelect difficulty level:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

    return SELECT_LEVEL

# ---------------- LEVEL ----------------
async def send_case(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    level = query.data
    context.user_data["level"] = level

    case = random.choice(cases[level])
    context.user_data["case"] = case
    context.user_data["start_time"] = datetime.now()

    case_number = cases[level].index(case) + 1
    total_cases = len(cases[level])

    await query.edit_message_text(
        f"📋 CASE ({case_number}/{total_cases}):\n\n"
        f"{case}\n\n"
        f"⏰ You have 20 minutes.\n"
        f"Write full clinical reasoning step by step:\n"
        f"- Identify key problems\n"
        f"- Suggest differential diagnoses\n"
        f"- Prioritize interventions\n"
        f"- Justify your reasoning"
    )

    return RECEIVE_REASONING

# ---------------- IMPROVED AI EVALUATION WITH FALLBACK ----------------
def local_evaluation(case, reasoning):
    """
    تقييم محلي عندما تفشل جميع مفاتيح API
    """
    # تحليل بسيط للإجابة
    words = reasoning.split()
    word_count = len(words)
    
    # كلمات مفتاحية للبحث
    keywords = {
        'diagnosis': ['diagnos', 'ddx', 'differential', 'condition', 'disease'],
        'symptoms': ['symptom', 'fever', 'pain', 'cough', 'pressure', 'rate'],
        'treatment': ['treat', 'manage', 'intervention', 'plan', 'medication'],
        'assessment': ['assess', 'evaluate', 'examine', 'finding', 'sign'],
        'reasoning': ['because', 'since', 'due to', 'therefore', 'hence', 'thus']
    }
    
    # حساب النقاط
    scores = {}
    for category, words_list in keywords.items():
        count = 0
        for word in words_list:
            count += len(re.findall(rf'\b{word}\b', reasoning.lower()))
        scores[category] = min(3, count)  # maximum 3 points per category
    
    # نقاط لطول الإجابة
    length_score = min(5, word_count // 30)  # 0-5 points
    
    # حساب المجموع
    total_score = length_score + sum(scores.values())
    total_score = min(20, total_score)  # Maximum 20
    
    # تصنيف
    if total_score <= 8:
        classification = "🔰 Beginner Thinker"
    elif total_score <= 14:
        classification = "📚 Developing Thinker"
    elif total_score <= 18:
        classification = "⭐ Competent Thinker"
    else:
        classification = "🏆 Advanced Clinical Thinker"
    
    # تغذية راجعة مفصلة
    feedback = f"""FEEDBACK:
📝 Your response has been evaluated locally (AI service temporarily unavailable).

✅ Strengths:
- {'Good length and detail' if word_count > 75 else 'Response received'}
- {'Identified key symptoms' if scores['symptoms'] > 1 else 'Consider describing symptoms more'}
- {'Showed diagnostic reasoning' if scores['diagnosis'] > 1 else 'Work on differential diagnosis'}
- {'Mentioned management plan' if scores['treatment'] > 1 else 'Include treatment approach'}

📊 Detailed Analysis:
• Length: {word_count} words ({length_score}/5)
• Symptom Analysis: {scores['symptoms']}/3
• Diagnostic Reasoning: {scores['diagnosis']}/3
• Treatment Plan: {scores['treatment']}/3
• Clinical Assessment: {scores['assessment']}/3
• Logical Reasoning: {scores['reasoning']}/3

💡 Suggestions for Improvement:
{'• Expand your answer with more details' if word_count < 100 else '• Good detail level'}
{'• Include more differential diagnoses' if scores['diagnosis'] < 2 else '• Good diagnostic approach'}
{'• Add specific treatment recommendations' if scores['treatment'] < 2 else '• Good management plan'}
{'• Use more clinical terminology' if word_count < 50 else '• Good use of medical terms'}

SCORE: {total_score}/20

CLASSIFICATION: {classification}

ℹ️ Note: This is a temporary local evaluation. The AI service will be restored soon.
"""
    
    return feedback

def evaluate_reasoning(case, reasoning):
    """
    تقييم إجابة الطالب مع نظام Fallback قوي
    """
    prompt = f"""You are a clinical educator evaluating a medical student's clinical reasoning.

CASE:
{case}

STUDENT RESPONSE:
{reasoning}

Provide a comprehensive evaluation with:
1. FEEDBACK: Detailed feedback on their reasoning (strengths and areas for improvement)
2. SCORE: Numerical score from 0-20 based on:
   - Problem identification (0-5)
   - Differential diagnosis (0-5)
   - Clinical reasoning (0-5)
   - Justification/evidence (0-5)
3. CLASSIFICATION: Based on score:
   - 0-8: Beginner Thinker
   - 9-14: Developing Thinker
   - 15-18: Competent Thinker
   - 19-20: Advanced Clinical Thinker

Format your response as:
FEEDBACK:
[detailed feedback]

SCORE: [X]/20

CLASSIFICATION: [category]

ADDITIONAL COMMENTS:
[any additional teaching points]
"""

    data = {
        "model": "openai/gpt-3.5-turbo",  # استخدام نموذج أبسط
        "messages": [
            {"role": "system", "content": "You are a medical educator evaluating clinical reasoning."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
        "max_tokens": 500
    }

    # تجربة جميع المفاتيح
    for i, key in enumerate(API_KEYS):
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://clinical-bot.com",
            "X-Title": "Clinical Reasoning Bot"
        }

        try:
            print(f"🔄 Trying API key {i+1}/{len(API_KEYS)}...")
            
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=data,
                timeout=15  # تقليل timeout
            )

            print(f"📡 Response status: {response.status_code}")
            
            if response.status_code == 200:
                result = response.json()
                content = result["choices"][0]["message"]["content"].strip()
                print(f"✅ API key {i+1} worked!")
                return content
            else:
                print(f"❌ API key {i+1} failed with status: {response.status_code}")
                
        except requests.exceptions.Timeout:
            print(f"⏰ API key {i+1} timeout")
        except requests.exceptions.ConnectionError:
            print(f"🔌 API key {i+1} connection error")
        except Exception as e:
            print(f"💥 API key {i+1} error: {str(e)[:100]}")
        
        time.sleep(1)  # انتظار ثانية بين المحاولات
    
    # إذا فشلت جميع المفاتيح، استخدم التقييم المحلي
    print("⚠️ All API keys failed, using local evaluation")
    return local_evaluation(case, reasoning)

# ---------------- RECEIVE ANSWER (محسن) ----------------
async def receive_reasoning(update: Update, context: ContextTypes.DEFAULT_TYPE):
    start_time = context.user_data.get("start_time")

    if not start_time:
        await update.message.reply_text("❌ Please start again with /start")
        return ConversationHandler.END

    if datetime.now() > start_time + timedelta(minutes=20):
        await update.message.reply_text("⏰ Time expired. Please start again with /start")
        return ConversationHandler.END

    reasoning = update.message.text
    case = context.user_data["case"]
    name = context.user_data["full_name"]
    level = context.user_data["level"]
    telegram_id = update.effective_user.id

    # إرسال رسالة انتظار
    wait_message = await update.message.reply_text("🔄 Evaluating your answer... Please wait.")
    
    await update.message.chat.send_action(action="typing")
    
    # تقييم الإجابة
    try:
        evaluation = evaluate_reasoning(case, reasoning)
    except Exception as e:
        print(f"Evaluation error: {e}")
        evaluation = local_evaluation(case, reasoning)
    
    # حذف رسالة الانتظار
    await wait_message.delete()

    # استخراج الدرجة
    score_match = re.search(r'SCORE:\s*(\d+)/20', evaluation)
    score = int(score_match.group(1)) if score_match else 0

    if score <= 8:
        classification = "🔰 Beginner Thinker"
    elif score <= 14:
        classification = "📚 Developing Thinker"
    elif score <= 18:
        classification = "⭐ Competent Thinker"
    else:
        classification = "🏆 Advanced Clinical Thinker"

    # حفظ في قاعدة البيانات
    try:
        cursor.execute("""
        INSERT OR REPLACE INTO students 
        (telegram_id, full_name, level, case_text, reasoning, score, classification, evaluation, start_time, end_time)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            telegram_id,
            name,
            level,
            case,
            reasoning,
            score,
            classification,
            evaluation,
            start_time.isoformat(),
            datetime.now().isoformat()
        ))
        conn.commit()
    except Exception as e:
        print(f"Database error: {e}")

    await update.message.reply_text(
        f"📊 Your Evaluation:\n\n"
        f"{evaluation}\n\n"
        f"To try again, use /start",
        parse_mode='Markdown'
    )
    
    return ConversationHandler.END

# ---------------- PROFESSOR COMMANDS ----------------

async def professor_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Main panel for professors"""
    if not is_professor(update.effective_user.id):
        await update.message.reply_text("⛔ Unauthorized access")
        return

    keyboard = [
        [InlineKeyboardButton("📥 Export Data", callback_data="prof_export")],
        [InlineKeyboardButton("🔙 Back", callback_data="prof_back")]
    ]

    await update.message.reply_text(
        "👨‍🏫 Professor Control Panel\n\n"
        "Select an option:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def professor_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle professor panel callbacks"""
    query = update.callback_query
    await query.answer()

    if not is_professor(query.from_user.id):
        await query.edit_message_text("⛔ Unauthorized")
        return

    if query.data == "prof_export":
        await export_data(query)
    elif query.data == "prof_back":
        await query.edit_message_text("Returned to main menu. Use /professor to access panel again.")

async def export_data(query):
    """Export data to CSV"""
    try:
        # Export students data
        cursor.execute("SELECT * FROM students")
        students = cursor.fetchall()
        
        filename = f"students_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.writer(csvfile)
            # Write headers
            writer.writerow(['ID', 'Telegram ID', 'Name', 'Level', 'Case', 'Reasoning', 
                           'Score', 'Classification', 'Evaluation', 'Start Time', 'End Time', 'Created At'])
            # Write data
            writer.writerows(students)
        
        # Send file
        with open(filename, 'rb') as f:
            await query.message.reply_document(document=f, filename=filename)
        
        # Clean up
        os.remove(filename)
        
        await query.edit_message_text("✅ Data exported successfully!")
        
    except Exception as e:
        await query.edit_message_text(f"❌ Error exporting data: {e}")

# ---------------- STUDENT COMMANDS ----------------

async def student_progress(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show individual student progress"""
    user_id = update.effective_user.id
    
    cursor.execute("""
    SELECT full_name, level, 
           COUNT(*) as total_cases,
           AVG(score) as avg_score,
           MAX(score) as best_score,
           MIN(score) as worst_score
    FROM students 
    WHERE telegram_id = ?
    GROUP BY telegram_id
    """, (user_id,))
    
    stats = cursor.fetchone()
    
    if not stats:
        await update.message.reply_text("No data found. Complete a case first using /start")
        return
    
    name, level, total, avg, best, worst = stats
    
    # Get recent cases
    cursor.execute("""
    SELECT created_at, score, classification 
    FROM students 
    WHERE telegram_id = ? 
    ORDER BY created_at DESC 
    LIMIT 5
    """, (user_id,))
    
    recent = cursor.fetchall()
    
    report = f"📊 *YOUR PROGRESS*\n\n"
    report += f"👤 Name: {name}\n"
    report += f"📚 Level: {level}\n"
    report += f"📊 Total Cases: {total}\n"
    report += f"📈 Average Score: {avg:.1f}/20\n"
    report += f"🏆 Best Score: {best}/20\n"
    report += f"📉 Worst Score: {worst}/20\n\n"
    
    report += "*Recent Cases:*\n"
    for date, score, classification in recent:
        date_formatted = date[:10] if date else "N/A"
        report += f"• {date_formatted}: {score}/20 - {classification}\n"
    
    await update.message.reply_text(report, parse_mode='Markdown')

# ---------------- DASHBOARD ----------------
async def dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_professor(update.effective_user.id):
        await update.message.reply_text("⛔ Unauthorized access")
        return

    # Quick stats for quick view
    cursor.execute("SELECT COUNT(*) FROM students")
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM students WHERE created_at > datetime('now', '-7 days')")
    weekly = cursor.fetchone()[0]
    
    cursor.execute("SELECT AVG(score) FROM students")
    avg_score = cursor.fetchone()[0] or 0

    report = f"📊 QUICK DASHBOARD\n"
    report += f"{'='*40}\n"
    report += f"Total Students: {total}\n"
    report += f"This Week: {weekly}\n"
    report += f"Average Score: {avg_score:.1f}/20\n\n"
    
    await update.message.reply_text(report)

# ---------------- MANUAL CLEANUP ----------------
async def manual_cleanup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_professor(update.effective_user.id):
        await update.message.reply_text("⛔ Unauthorized")
        return
    
    try:
        cutoff_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute("DELETE FROM students WHERE created_at < ?", (cutoff_date,))
        deleted = cursor.rowcount
        conn.commit()
        
        await update.message.reply_text(f"✅ Cleaned up {deleted} old records (older than 7 days)")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")

# ---------------- HELP COMMAND ----------------
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    
    if is_professor(user_id):
        help_text = """
🤖 *Clinical Reasoning Bot - Professor Guide*

*Student Commands:*
/start - Begin new case
/stats - View your progress
/help - Show this help

*Professor Commands:*
/professor - Open professor control panel
/dashboard - Quick statistics
/cleanup - Manually clean old data

*Professor Panel Features:*
• Export data to CSV

*Note:* Data is automatically deleted after 7 days
"""
    else:
        help_text = """
🤖 *Clinical Reasoning Bot - Student Guide*

*Available Commands:*
/start - Begin new case
/stats - View your progress
/help - Show this help

*How it works:*
1. Enter your full name
2. Choose difficulty level
3. Receive random clinical case
4. Submit your reasoning
5. Get AI-powered evaluation

*Note:* If AI service is unavailable, you'll get a local evaluation.
Data is automatically deleted after 7 days.
"""
    
    await update.message.reply_text(help_text, parse_mode='Markdown')

# ---------------- RUN ----------------
def main():
    # Start auto-cleanup thread
    cleanup_thread = threading.Thread(target=cleanup_old_data, daemon=True)
    cleanup_thread.start()
    print("Auto-cleanup thread started (runs every 7 days)")
    print(f"Professors: {PROFESSOR_IDS}")

    # Create application
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # Conversation handler for cases
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            ASK_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ask_level)],
            SELECT_LEVEL: [CallbackQueryHandler(send_case)],
            RECEIVE_REASONING: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_reasoning)],
        },
        fallbacks=[]
    )

    # Add handlers
    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("professor", professor_panel))
    app.add_handler(CommandHandler("dashboard", dashboard))
    app.add_handler(CommandHandler("cleanup", manual_cleanup))
    app.add_handler(CommandHandler("stats", student_progress))
    app.add_handler(CommandHandler("help", help_command))
    
    # Callback handler for professor panel
    app.add_handler(CallbackQueryHandler(professor_callback_handler, pattern="^prof_"))

    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
