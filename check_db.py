import sqlite3

conn = sqlite3.connect(r'd:\job_scanner\data\jobs.db')
cursor = conn.cursor()

cols = [r[1] for r in cursor.execute('PRAGMA table_info(jobs)').fetchall()]
print("Columns:", cols)

qa_jobs = cursor.execute("""
    SELECT title, company, location, salary 
    FROM jobs 
    WHERE lower(title) LIKE '%qa%' 
       OR lower(title) LIKE '%test%' 
       OR lower(title) LIKE '%cad%'
       OR lower(title) LIKE '%quality%'
""").fetchall()

cad_jobs = cursor.execute("""
    SELECT title, company, location, gaps, matched_skills 
    FROM jobs 
    WHERE lower(title) LIKE '%cad%' 
       OR lower(title) LIKE '%semiconductor%' 
       OR lower(title) LIKE '%layout%' 
       OR lower(title) LIKE '%physical design%'
       OR lower(company) LIKE '%microchip%'
""").fetchall()

print(f"\nFound {len(cad_jobs)} CAD/Semiconductor jobs in local jobs.db:")
for job in cad_jobs:
    print(f" - {job[0]} at {job[1]} ({job[2]})")
    print(f"   Skills matched: {job[4]}")
    print(f"   Gaps: {job[3]}")

