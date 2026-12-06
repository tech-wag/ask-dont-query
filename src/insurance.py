"""A second synthetic database: property and casualty insurance claims.

Like the lending database, it is generated with a fixed seed and follows internal
conventions that no model can know in advance, here in a different domain:

  * claim status with three spellings of 'open' ('O', 'OPEN', 'open')
  * policy status with three spellings of 'in force' ('INF', 'In Force', 'inforce')
  * line-of-business, loss-cause, team and territory codes ('HO', 'WTR', 'SIU', 'SE-02')
  * money stored in cents
  * non-catastrophe claims marked 'NONE' rather than NULL
  * three date formats: DD-MON-YYYY, ISO, and MM-DD-YY
  * flags stored as 'T'/'F'
"""
import random
import sqlite3

LOB = ["PA", "HO", "CO", "BOP", "UMB"]
LOB_W = [0.45, 0.25, 0.12, 0.12, 0.06]
POL_STATUS = ["INF", "In Force", "inforce", "CNX", "LAP", "PND"]
POL_STATUS_W = [0.42, 0.14, 0.09, 0.15, 0.12, 0.08]
TERR = ["SE-01", "SE-02", "NE-01", "NE-02", "MW-01", "SW-01", "W-01"]
SEGMENT = ["IND", "SB"]
TIER = ["GLD", "SLV", "BRZ"]
CAUSE = {"PA": ["COLL", "THFT", "HAIL", "GLASS"], "HO": ["WTR", "FIRE", "WIND", "HAIL", "THFT"],
         "CO": ["WTR", "FIRE", "THFT"], "BOP": ["FIRE", "WTR", "THFT", "LIAB"], "UMB": ["LIAB"]}
CLM_STATUS = ["O", "OPEN", "open", "C", "DEN"]
CLM_STATUS_W = [0.12, 0.08, 0.05, 0.62, 0.13]
CATS = ["CAT24-HU", "CAT24-HL", "CAT25-WS"]
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
ADJUSTERS = [(1, "J. Ortiz", "FLD"), (2, "M. Chen", "FLD"), (3, "R. Patel", "DESK"),
             (4, "S. Okafor", "DESK"), (5, "L. Novak", "DESK"), (6, "D. Brooks", "SIU"),
             (7, "A. Silva", "SIU"), (8, "K. Muller", "FLD")]


def build(db_path="insurance.db", seed=11):
    rnd = random.Random(seed)
    con = sqlite3.connect(db_path)
    con.executescript("""
        DROP TABLE IF EXISTS holders; DROP TABLE IF EXISTS policies;
        DROP TABLE IF EXISTS claims; DROP TABLE IF EXISTS adjusters;
        CREATE TABLE adjusters (adj_id INTEGER, adj_nm TEXT, team_cd TEXT);
        CREATE TABLE holders (holder_id INTEGER, segment_cd TEXT, tier_cd TEXT, terr_cd TEXT);
        CREATE TABLE policies (pol_no TEXT, holder_id INTEGER, lob_cd TEXT, pol_status TEXT,
            eff_dt TEXT, annual_prem_cents INTEGER);
        CREATE TABLE claims (claim_no TEXT, pol_no TEXT, adj_id INTEGER, loss_dt TEXT, rpt_dt TEXT,
            cause_cd TEXT, clm_status TEXT, paid_cents INTEGER, fraud_ind TEXT, cat_cd TEXT);
    """)
    con.executemany("INSERT INTO adjusters VALUES (?,?,?)", ADJUSTERS)
    holders, policies, claims = [], [], []
    pol_seq = clm_seq = 1
    for hid in range(1, 1501):
        seg = rnd.choices(SEGMENT, [0.8, 0.2])[0]
        holders.append((hid, seg, rnd.choices(TIER, [0.15, 0.35, 0.5])[0], rnd.choice(TERR)))
        for _ in range(rnd.choices([1, 2, 3], [0.6, 0.3, 0.1])[0]):
            lob = rnd.choices(LOB, LOB_W)[0]
            if seg == "IND" and lob == "BOP":
                lob = "HO"
            pol = f"P-{pol_seq:06d}"
            pol_seq += 1
            ey, em, ed = rnd.randint(2019, 2025), rnd.randint(1, 12), rnd.randint(1, 28)
            prem = {"PA": 140000, "HO": 180000, "CO": 90000, "BOP": 420000, "UMB": 45000}[lob]
            policies.append((pol, hid, lob, rnd.choices(POL_STATUS, POL_STATUS_W)[0],
                             f"{em:02d}-{ed:02d}-{ey % 100:02d}", rnd.randint(prem // 2, prem * 3 // 2)))
            for _ in range(rnd.choices([0, 1, 2, 3], [0.55, 0.3, 0.1, 0.05])[0]):
                cause = rnd.choice(CAUSE[lob])
                ly, lm, ld = rnd.randint(max(ey, 2022), 2025), rnd.randint(1, 12), rnd.randint(1, 28)
                rd = min(ld + rnd.randint(0, 9), 28)
                status = rnd.choices(CLM_STATUS, CLM_STATUS_W)[0]
                paid = rnd.randint(5000, 2500000) if status == "C" else 0
                cat = "NONE"
                if cause in ("WIND", "HAIL") and rnd.random() < 0.5:
                    cat = {"WIND": "CAT24-HU" if ly == 2024 else "CAT25-WS", "HAIL": "CAT24-HL"}[cause]
                claims.append((f"C-{ly}-{clm_seq:05d}", pol, rnd.choice(ADJUSTERS)[0],
                               f"{ld:02d}-{MON[lm - 1]}-{ly}", f"{ly}-{lm:02d}-{rd:02d}", cause, status,
                               paid, rnd.choices(["T", "F"], [0.06, 0.94])[0], cat))
                clm_seq += 1
    con.executemany("INSERT INTO holders VALUES (?,?,?,?)", holders)
    con.executemany("INSERT INTO policies VALUES (?,?,?,?,?,?)", policies)
    con.executemany("INSERT INTO claims VALUES (?,?,?,?,?,?,?,?,?,?)", claims)
    con.commit()
    return con


TABLES = ["adjusters", "holders", "policies", "claims"]
INFORCE = "pol_status IN ('INF', 'In Force', 'inforce')"
OPEN = "clm_status IN ('O', 'OPEN', 'open')"

QUESTIONS = [
    # ---- I1: single table, internal codes and formats ----
    ("i01", "I1", "How many policies are currently in force?",
     f"SELECT COUNT(*) FROM policies WHERE {INFORCE}"),
    ("i02", "I1", "How many homeowners policies do we have?",
     "SELECT COUNT(*) FROM policies WHERE lob_cd = 'HO'"),
    ("i03", "I1", "How many personal auto policies were cancelled?",
     "SELECT COUNT(*) FROM policies WHERE lob_cd = 'PA' AND pol_status = 'CNX'"),
    ("i04", "I1", "How many policies have lapsed?",
     "SELECT COUNT(*) FROM policies WHERE pol_status = 'LAP'"),
    ("i05", "I1", "How many claims were caused by water damage?",
     "SELECT COUNT(*) FROM claims WHERE cause_cd = 'WTR'"),
    ("i06", "I1", "How many hail claims were reported in 2024?",
     "SELECT COUNT(*) FROM claims WHERE cause_cd = 'HAIL' AND rpt_dt >= '2024-01-01' AND rpt_dt < '2025-01-01'"),
    ("i07", "I1", "How many claims are still open?",
     f"SELECT COUNT(*) FROM claims WHERE {OPEN}"),
    ("i08", "I1", "How many claims were denied?",
     "SELECT COUNT(*) FROM claims WHERE clm_status = 'DEN'"),
    ("i09", "I1", "How many claims were flagged as possible fraud?",
     "SELECT COUNT(*) FROM claims WHERE fraud_ind = 'T'"),
    ("i10", "I1", "How many claims were part of a catastrophe event?",
     "SELECT COUNT(*) FROM claims WHERE cat_cd <> 'NONE'"),
    ("i11", "I1", "How many claims came from the 2024 hurricane?",
     "SELECT COUNT(*) FROM claims WHERE cat_cd = 'CAT24-HU'"),
    ("i12", "I1", "How much have we paid in total on fire claims, in dollars?",
     "SELECT SUM(paid_cents) / 100.0 FROM claims WHERE cause_cd = 'FIRE'"),
    ("i13", "I1", "How many losses happened in March 2025?",
     "SELECT COUNT(*) FROM claims WHERE loss_dt LIKE '%-MAR-2025'"),
    ("i14", "I1", "How many policies took effect in 2023?",
     "SELECT COUNT(*) FROM policies WHERE substr(eff_dt, 7, 2) = '23'"),
    ("i15", "I1", "What is the total annual premium of in-force business owner policies, in dollars?",
     f"SELECT SUM(annual_prem_cents) / 100.0 FROM policies WHERE lob_cd = 'BOP' AND {INFORCE}"),
    ("i16", "I1", "How many gold-tier policyholders do we have?",
     "SELECT COUNT(*) FROM holders WHERE tier_cd = 'GLD'"),
    ("i17", "I1", "How many small-business policyholders are in the Southeast?",
     "SELECT COUNT(*) FROM holders WHERE segment_cd = 'SB' AND terr_cd IN ('SE-01', 'SE-02')"),
    ("i18", "I1", "Which cause of loss has the most claims?",
     "SELECT cause_cd FROM claims GROUP BY cause_cd ORDER BY COUNT(*) DESC LIMIT 1"),
    ("i19", "I1", "How many claims were reported in the first quarter of 2025?",
     "SELECT COUNT(*) FROM claims WHERE rpt_dt >= '2025-01-01' AND rpt_dt <= '2025-03-31'"),
    ("i20", "I1", "How many open theft claims are there?",
     f"SELECT COUNT(*) FROM claims WHERE cause_cd = 'THFT' AND {OPEN}"),

    # ---- I2: joins across tables ----
    ("i21", "I2", "How many open claims are being handled by the special investigations unit?",
     f"SELECT COUNT(*) FROM claims c JOIN adjusters a ON c.adj_id = a.adj_id WHERE a.team_cd = 'SIU' AND c.{OPEN}"),
    ("i22", "I2", "Which adjuster has closed the most claims? Give the adjuster's name.",
     "SELECT a.adj_nm FROM claims c JOIN adjusters a ON c.adj_id = a.adj_id WHERE c.clm_status = 'C' GROUP BY a.adj_nm ORDER BY COUNT(*) DESC LIMIT 1"),
    ("i23", "I2", "How many water damage claims were made on condo policies?",
     "SELECT COUNT(*) FROM claims c JOIN policies p ON c.pol_no = p.pol_no WHERE c.cause_cd = 'WTR' AND p.lob_cd = 'CO'"),
    ("i24", "I2", "How much did we pay on auto collision claims in the Southeast, in dollars?",
     "SELECT SUM(c.paid_cents) / 100.0 FROM claims c JOIN policies p ON c.pol_no = p.pol_no JOIN holders h ON p.holder_id = h.holder_id WHERE c.cause_cd = 'COLL' AND h.terr_cd IN ('SE-01', 'SE-02')"),
    ("i25", "I2", "How many gold-tier policyholders have filed at least one claim?",
     "SELECT COUNT(DISTINCT h.holder_id) FROM holders h JOIN policies p ON p.holder_id = h.holder_id JOIN claims c ON c.pol_no = p.pol_no WHERE h.tier_cd = 'GLD'"),
    ("i26", "I2", "How many in-force policies have never had a claim?",
     f"SELECT COUNT(*) FROM policies p WHERE p.{INFORCE} AND NOT EXISTS (SELECT 1 FROM claims c WHERE c.pol_no = p.pol_no)"),
    ("i27", "I2", "What is the average amount paid, in dollars, on closed hail claims for homeowners policies?",
     "SELECT AVG(c.paid_cents) / 100.0 FROM claims c JOIN policies p ON c.pol_no = p.pol_no WHERE c.cause_cd = 'HAIL' AND c.clm_status = 'C' AND p.lob_cd = 'HO'"),
    ("i28", "I2", "How many claims flagged as possible fraud are on small-business customers' policies?",
     "SELECT COUNT(*) FROM claims c JOIN policies p ON c.pol_no = p.pol_no JOIN holders h ON p.holder_id = h.holder_id WHERE c.fraud_ind = 'T' AND h.segment_cd = 'SB'"),
    ("i29", "I2", "Which line of business has paid the most on claims in total?",
     "SELECT p.lob_cd FROM claims c JOIN policies p ON c.pol_no = p.pol_no GROUP BY p.lob_cd ORDER BY SUM(c.paid_cents) DESC LIMIT 1"),
    ("i30", "I2", "How many claims reported in 2024 did desk adjusters close?",
     "SELECT COUNT(*) FROM claims c JOIN adjusters a ON c.adj_id = a.adj_id WHERE a.team_cd = 'DESK' AND c.clm_status = 'C' AND c.rpt_dt >= '2024-01-01' AND c.rpt_dt < '2025-01-01'"),
]

# Questions whose answer is a tie for first place (see questions.TIES).
TIES = {}
