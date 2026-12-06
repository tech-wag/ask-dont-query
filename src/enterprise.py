"""A synthetic 'enterprise' lending database and questions for it.

Why a second dataset: the football data is public and widely used, so a large
model may already know its exact team and tournament names from training. This
database is generated here with a fixed seed. Its codes and formats are
internal conventions that no model can know in advance, which is the situation
content grounding is meant for:

  * status codes with several spellings for the same meaning ('ACTV', 'Active', 'actv')
  * internal region, segment, product and channel codes ('R-SE', 'PRV', 'PL-36', 'IVR')
  * three date formats in three tables (ISO, MM/DD/YYYY, YYYYMMDD)
  * flags stored as 'Y'/'N' and '1'/'0'

Everything is generated deterministically, so every run builds the same data.
"""
import random
import sqlite3

REGIONS = ["R-NE", "R-SE", "R-MW", "R-SW", "R-W"]
SEGMENTS = ["RTL", "SMB", "PRV"]
STATUS = ["ACTV", "Active", "actv", "DORM", "CLSD", "PEND"]
STATUS_W = [0.40, 0.15, 0.10, 0.15, 0.12, 0.08]
BANDS = ["A1", "A2", "B1", "B2", "C1", "C2", "C3"]
PRODUCTS = ["CC-PLAT", "CC-STD", "PL-36", "PL-60", "AUTO-48", "HELOC"]
CHANNELS = ["WEB", "IVR", "BRCH", "ACH"]
BRANCHES = [
    (1, "ATL Peachtree", "R-SE"), (2, "MIA Brickell", "R-SE"), (3, "NYC Midtown", "R-NE"),
    (4, "BOS Back Bay", "R-NE"), (5, "CHI Loop", "R-MW"), (6, "DET Midtown", "R-MW"),
    (7, "DAL Uptown", "R-SW"), (8, "PHX Central", "R-SW"), (9, "SEA Downtown", "R-W"),
    (10, "SFO Market St", "R-W"),
]


def build(db_path="enterprise.db", seed=7):
    rnd = random.Random(seed)
    con = sqlite3.connect(db_path)
    con.executescript("""
        DROP TABLE IF EXISTS branches; DROP TABLE IF EXISTS customers;
        DROP TABLE IF EXISTS accounts; DROP TABLE IF EXISTS payments;
        CREATE TABLE branches (branch_id INTEGER, branch_nm TEXT, region_cd TEXT);
        CREATE TABLE customers (cust_id INTEGER, branch_id INTEGER, region_cd TEXT,
            segment_cd TEXT, cust_status TEXT, risk_band TEXT, onboard_dt TEXT);
        CREATE TABLE accounts (acct_id INTEGER, cust_id INTEGER, product_cd TEXT,
            open_dt TEXT, active_flag TEXT, credit_limit INTEGER, balance INTEGER);
        CREATE TABLE payments (pmt_id INTEGER, acct_id INTEGER, pmt_dt TEXT,
            amount INTEGER, channel_cd TEXT, late_ind TEXT);
    """)
    con.executemany("INSERT INTO branches VALUES (?,?,?)", BRANCHES)
    customers, accounts, payments = [], [], []
    acct_id = pmt_id = 1
    for cust_id in range(1, 2001):
        b = rnd.choice(BRANCHES)
        status = rnd.choices(STATUS, STATUS_W)[0]
        y, m, d = rnd.randint(2015, 2025), rnd.randint(1, 12), rnd.randint(1, 28)
        customers.append((cust_id, b[0], b[2], rnd.choices(SEGMENTS, [0.7, 0.2, 0.1])[0],
                          status, rnd.choice(BANDS), f"{m:02d}/{d:02d}/{y}"))
        for _ in range(rnd.choices([0, 1, 2, 3], [0.08, 0.5, 0.3, 0.12])[0]):
            prod = rnd.choice(PRODUCTS)
            oy = max(y, rnd.randint(2016, 2025))
            om, od = rnd.randint(1, 12), rnd.randint(1, 28)
            active = "N" if status == "CLSD" else rnd.choices(["Y", "N"], [0.85, 0.15])[0]
            limit = rnd.choice([2000, 5000, 10000, 25000]) if prod.startswith("CC") else 0
            principal = {"PL-36": 15000, "PL-60": 30000, "AUTO-48": 28000, "HELOC": 60000}.get(prod, limit)
            balance = rnd.randint(0, principal) if active == "Y" else 0
            accounts.append((acct_id, cust_id, prod, f"{oy}-{om:02d}-{od:02d}", active, limit, balance))
            for _ in range(rnd.randint(0, 12)):
                py, pm, pd_ = rnd.randint(oy, 2025), rnd.randint(1, 12), rnd.randint(1, 28)
                payments.append((pmt_id, acct_id, f"{py}{pm:02d}{pd_:02d}", rnd.randint(25, 1500),
                                 rnd.choices(CHANNELS, [0.45, 0.15, 0.1, 0.3])[0],
                                 rnd.choices(["0", "1"], [0.9, 0.1])[0]))
                pmt_id += 1
            acct_id += 1
    con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?)", customers)
    con.executemany("INSERT INTO accounts VALUES (?,?,?,?,?,?,?)", accounts)
    con.executemany("INSERT INTO payments VALUES (?,?,?,?,?,?)", payments)
    con.commit()
    return con


TABLES = ["branches", "customers", "accounts", "payments"]

ACTIVE = "cust_status IN ('ACTV', 'Active', 'actv')"

QUESTIONS = [
    # ---- E1: single table, internal codes and formats ----
    ("e01", "E1", "How many active customers do we have?",
     f"SELECT COUNT(*) FROM customers WHERE {ACTIVE}"),
    ("e02", "E1", "How many customers are dormant?",
     "SELECT COUNT(*) FROM customers WHERE cust_status = 'DORM'"),
    ("e03", "E1", "How many customers are in the Southeast region?",
     "SELECT COUNT(*) FROM customers WHERE region_cd = 'R-SE'"),
    ("e04", "E1", "How many active small-business customers are there?",
     f"SELECT COUNT(*) FROM customers WHERE segment_cd = 'SMB' AND {ACTIVE}"),
    ("e05", "E1", "How many private banking customers do we have?",
     "SELECT COUNT(*) FROM customers WHERE segment_cd = 'PRV'"),
    ("e06", "E1", "How many platinum credit card accounts are currently open?",
     "SELECT COUNT(*) FROM accounts WHERE product_cd = 'CC-PLAT' AND active_flag = 'Y'"),
    ("e07", "E1", "How many personal loan accounts are there in total?",
     "SELECT COUNT(*) FROM accounts WHERE product_cd IN ('PL-36', 'PL-60')"),
    ("e08", "E1", "How many 36-month personal loans were opened in 2024?",
     "SELECT COUNT(*) FROM accounts WHERE product_cd = 'PL-36' AND open_dt >= '2024-01-01' AND open_dt < '2025-01-01'"),
    ("e09", "E1", "How many customers were onboarded in 2023?",
     "SELECT COUNT(*) FROM customers WHERE substr(onboard_dt, 7, 4) = '2023'"),
    ("e10", "E1", "How many payments were made in March 2025?",
     "SELECT COUNT(*) FROM payments WHERE pmt_dt >= '20250301' AND pmt_dt <= '20250331'"),
    ("e11", "E1", "How many payments were late?",
     "SELECT COUNT(*) FROM payments WHERE late_ind = '1'"),
    ("e12", "E1", "How many payments came in over the phone?",
     "SELECT COUNT(*) FROM payments WHERE channel_cd = 'IVR'"),
    ("e13", "E1", "How many payments were made at a branch in 2025?",
     "SELECT COUNT(*) FROM payments WHERE channel_cd = 'BRCH' AND pmt_dt >= '20250101' AND pmt_dt <= '20251231'"),
    ("e14", "E1", "What was the total amount paid online in 2024?",
     "SELECT SUM(amount) FROM payments WHERE channel_cd = 'WEB' AND pmt_dt >= '20240101' AND pmt_dt <= '20241231'"),
    ("e15", "E1", "What is the total credit limit on open platinum cards?",
     "SELECT SUM(credit_limit) FROM accounts WHERE product_cd = 'CC-PLAT' AND active_flag = 'Y'"),
    ("e16", "E1", "How many auto loan accounts are closed?",
     "SELECT COUNT(*) FROM accounts WHERE product_cd = 'AUTO-48' AND active_flag = 'N'"),
    ("e17", "E1", "How many customers are in risk band C?",
     "SELECT COUNT(*) FROM customers WHERE risk_band IN ('C1', 'C2', 'C3')"),
    ("e18", "E1", "How many pending customers are in the Midwest?",
     "SELECT COUNT(*) FROM customers WHERE cust_status = 'PEND' AND region_cd = 'R-MW'"),
    ("e19", "E1", "How many payments were made by direct debit in the first quarter of 2025?",
     "SELECT COUNT(*) FROM payments WHERE channel_cd = 'ACH' AND pmt_dt >= '20250101' AND pmt_dt <= '20250331'"),
    ("e20", "E1", "Which region has the most active customers?",
     f"SELECT region_cd FROM customers WHERE {ACTIVE} GROUP BY region_cd ORDER BY COUNT(*) DESC LIMIT 1"),

    # ---- E2: joins across tables ----
    ("e21", "E2", "How many open home equity lines belong to customers in the Northeast?",
     "SELECT COUNT(*) FROM accounts a JOIN customers c ON a.cust_id = c.cust_id WHERE a.product_cd = 'HELOC' AND a.active_flag = 'Y' AND c.region_cd = 'R-NE'"),
    ("e22", "E2", "Which branch has the most customers? Give the branch name.",
     "SELECT b.branch_nm FROM customers c JOIN branches b ON c.branch_id = b.branch_id GROUP BY b.branch_nm ORDER BY COUNT(*) DESC LIMIT 1"),
    ("e23", "E2", "How many late payments did Southeast customers make in 2024?",
     "SELECT COUNT(*) FROM payments p JOIN accounts a ON p.acct_id = a.acct_id JOIN customers c ON a.cust_id = c.cust_id WHERE c.region_cd = 'R-SE' AND p.late_ind = '1' AND p.pmt_dt >= '20240101' AND p.pmt_dt <= '20241231'"),
    ("e24", "E2", "How many active customers hold more than one account?",
     f"SELECT COUNT(*) FROM (SELECT c.cust_id FROM customers c JOIN accounts a ON a.cust_id = c.cust_id WHERE c.{ACTIVE} GROUP BY c.cust_id HAVING COUNT(*) > 1)"),
    ("e25", "E2", "How many customers have both a credit card and a personal loan?",
     "SELECT COUNT(*) FROM (SELECT cust_id FROM accounts GROUP BY cust_id HAVING SUM(product_cd IN ('CC-PLAT', 'CC-STD')) > 0 AND SUM(product_cd IN ('PL-36', 'PL-60')) > 0)"),
    ("e26", "E2", "What is the total amount paid by direct debit by private banking customers?",
     "SELECT SUM(p.amount) FROM payments p JOIN accounts a ON p.acct_id = a.acct_id JOIN customers c ON a.cust_id = c.cust_id WHERE c.segment_cd = 'PRV' AND p.channel_cd = 'ACH'"),
    ("e27", "E2", "How many customers of the Atlanta Peachtree branch are dormant?",
     "SELECT COUNT(*) FROM customers c JOIN branches b ON c.branch_id = b.branch_id WHERE b.branch_nm = 'ATL Peachtree' AND c.cust_status = 'DORM'"),
    ("e28", "E2", "How many customers have no accounts at all?",
     "SELECT COUNT(*) FROM customers c WHERE NOT EXISTS (SELECT 1 FROM accounts a WHERE a.cust_id = c.cust_id)"),
    ("e29", "E2", "Which product has the highest total outstanding balance on open accounts?",
     "SELECT product_cd FROM accounts WHERE active_flag = 'Y' GROUP BY product_cd ORDER BY SUM(balance) DESC LIMIT 1"),
    ("e30", "E2", "How many late phone payments were made on platinum card accounts?",
     "SELECT COUNT(*) FROM payments p JOIN accounts a ON p.acct_id = a.acct_id WHERE a.product_cd = 'CC-PLAT' AND p.channel_cd = 'IVR' AND p.late_ind = '1'"),
]


# Questions whose answer is a tie for first place (see questions.TIES).
TIES = {
    "e22": "WITH c AS (SELECT b.branch_nm, COUNT(*) n FROM customers c JOIN branches b ON c.branch_id = b.branch_id GROUP BY b.branch_nm) SELECT branch_nm FROM c WHERE n = (SELECT MAX(n) FROM c)",
}
