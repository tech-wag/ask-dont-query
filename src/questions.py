"""Evaluation questions for the international football results database.

Each question has a tier, the natural-language question as a business user
might phrase it, and reference ("gold") SQL that defines the correct answer.

Tiers
  T1 direct      wording matches the schema and stored values
  T2 values      the user's wording differs from the values stored in the data
                 (names, abbreviations, accents, TRUE/FALSE flags, tournament labels)
  T3 joins       the answer needs more than one table
  T4 analytics   multi-filter, union or grouped logic

Answers are computed by running the gold SQL on the pinned dataset, so they stay
correct for the snapshot used and are never typed by hand.
"""

QUESTIONS = [
    # ---------------- T1: direct ----------------
    ("q01", "T1", "How many matches are in the dataset?",
     "SELECT COUNT(*) FROM results"),
    ("q02", "T1", "How many matches did Brazil win at home?",
     "SELECT COUNT(*) FROM results WHERE home_team = 'Brazil' AND home_score > away_score"),
    ("q03", "T1", "How many matches did Argentina win as the away team?",
     "SELECT COUNT(*) FROM results WHERE away_team = 'Argentina' AND away_score > home_score"),
    ("q04", "T1", "How many matches ended 0-0?",
     "SELECT COUNT(*) FROM results WHERE home_score = 0 AND away_score = 0"),
    ("q05", "T1", "What is the highest number of goals a home team scored in a single match?",
     "SELECT MAX(home_score) FROM results"),
    ("q06", "T1", "How many matches were played in 2022?",
     "SELECT COUNT(*) FROM results WHERE date >= '2022-01-01' AND date < '2023-01-01'"),
    ("q07", "T1", "In which city was the earliest match in the dataset played?",
     "SELECT city FROM results ORDER BY date ASC LIMIT 1"),
    ("q08", "T1", "How many different tournaments appear in the results?",
     "SELECT COUNT(DISTINCT tournament) FROM results"),
    ("q09", "T1", "What is the average number of total goals per match?",
     "SELECT AVG(home_score + away_score) FROM results"),
    ("q10", "T1", "How many matches has Germany played in total, home or away?",
     "SELECT COUNT(*) FROM results WHERE home_team = 'Germany' OR away_team = 'Germany'"),
    ("q11", "T1", "How many goals were scored in total across all matches?",
     "SELECT SUM(home_score + away_score) FROM results"),
    ("q12", "T1", "Which team has played the most home matches?",
     "SELECT home_team FROM results GROUP BY home_team ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q13", "T1", "How many matches were played in the city of London?",
     "SELECT COUNT(*) FROM results WHERE city = 'London'"),
    ("q14", "T1", "How many penalty shootouts are recorded?",
     "SELECT COUNT(*) FROM shootouts"),
    ("q15", "T1", "How many recorded goals were own goals?",
     "SELECT COUNT(*) FROM goalscorers WHERE own_goal = 'TRUE'"),

    # ---------------- T2: wording differs from stored values ----------------
    ("q16", "T2", "How many World Cup matches has Brazil played, not counting qualifiers?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'FIFA World Cup' AND (home_team = 'Brazil' OR away_team = 'Brazil')"),
    ("q17", "T2", "How many matches did the USA win at home?",
     "SELECT COUNT(*) FROM results WHERE home_team = 'United States' AND home_score > away_score"),
    ("q18", "T2", "How many times have Korea and Japan played each other?",
     "SELECT COUNT(*) FROM results WHERE (home_team = 'South Korea' AND away_team = 'Japan') OR (home_team = 'Japan' AND away_team = 'South Korea')"),
    ("q19", "T2", "How many matches were played on neutral ground?",
     "SELECT COUNT(*) FROM results WHERE neutral = 'TRUE'"),
    ("q20", "T2", "How many matches has Côte d'Ivoire played?",
     "SELECT COUNT(*) FROM results WHERE home_team = 'Ivory Coast' OR away_team = 'Ivory Coast'"),
    ("q21", "T2", "How many Euro final-tournament matches has England played, excluding qualifiers?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'UEFA Euro' AND (home_team = 'England' OR away_team = 'England')"),
    ("q22", "T2", "How many Copa America matches ended in a draw?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'Copa América' AND home_score = away_score"),
    ("q23", "T2", "How many World Cup qualifiers did Holland win, home or away?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'FIFA World Cup qualification' AND ((home_team = 'Netherlands' AND home_score > away_score) OR (away_team = 'Netherlands' AND away_score > home_score))"),
    ("q24", "T2", "How many Africa Cup of Nations matches has Egypt won, excluding qualifiers?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'African Cup of Nations' AND ((home_team = 'Egypt' AND home_score > away_score) OR (away_team = 'Egypt' AND away_score > home_score))"),
    ("q25", "T2", "What is the current name of the team formerly called Zaire?",
     "SELECT current FROM former_names WHERE former = 'Zaïre'"),
    ("q26", "T2", "How many matches has Czechia played?",
     "SELECT COUNT(*) FROM results WHERE home_team = 'Czech Republic' OR away_team = 'Czech Republic'"),
    ("q27", "T2", "How many goals has Messi scored?",
     "SELECT COUNT(*) FROM goalscorers WHERE scorer = 'Lionel Messi' AND own_goal = 'FALSE'"),
    ("q28", "T2", "How many penalties has Ronaldo scored for Portugal?",
     "SELECT COUNT(*) FROM goalscorers WHERE scorer = 'Cristiano Ronaldo' AND team = 'Portugal' AND penalty = 'TRUE'"),
    ("q29", "T2", "How many friendly matches were played in 2019?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'Friendly' AND date >= '2019-01-01' AND date < '2020-01-01'"),
    ("q30", "T2", "How many CONCACAF Gold Cup matches has Mexico won, excluding qualifiers?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'Gold Cup' AND ((home_team = 'Mexico' AND home_score > away_score) OR (away_team = 'Mexico' AND away_score > home_score))"),
    ("q31", "T2", "How many Asian Cup qualifying matches did Iran play at home?",
     "SELECT COUNT(*) FROM results WHERE tournament = 'AFC Asian Cup qualification' AND home_team = 'Iran'"),
    ("q32", "T2", "How many matches has the UAE played?",
     "SELECT COUNT(*) FROM results WHERE home_team = 'United Arab Emirates' OR away_team = 'United Arab Emirates'"),
    ("q33", "T2", "How many matches were played in Rio?",
     "SELECT COUNT(*) FROM results WHERE city = 'Rio de Janeiro'"),
    ("q34", "T2", "How many Nations League matches has Spain won? Count only the UEFA competition.",
     "SELECT COUNT(*) FROM results WHERE tournament = 'UEFA Nations League' AND ((home_team = 'Spain' AND home_score > away_score) OR (away_team = 'Spain' AND away_score > home_score))"),
    ("q35", "T2", "How many penalty shootouts involving England did England lose?",
     "SELECT COUNT(*) FROM shootouts WHERE (home_team = 'England' OR away_team = 'England') AND winner <> 'England'"),

    # ---------------- T3: joins ----------------
    ("q36", "T3", "According to the goalscorer records, how many goals did Brazil score in World Cup final-tournament matches?",
     "SELECT COUNT(*) FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'FIFA World Cup' AND g.team = 'Brazil'"),
    ("q37", "T3", "Who has scored the most goals for Germany in World Cup final-tournament matches?",
     "SELECT g.scorer FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'FIFA World Cup' AND g.team = 'Germany' AND g.own_goal = 'FALSE' GROUP BY g.scorer ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q38", "T3", "How many penalty shootouts took place in World Cup final-tournament matches?",
     "SELECT COUNT(*) FROM shootouts s JOIN results r ON s.date = r.date AND s.home_team = r.home_team AND s.away_team = r.away_team WHERE r.tournament = 'FIFA World Cup'"),
    ("q39", "T3", "Which player has scored the most goals in Copa America matches?",
     "SELECT g.scorer FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'Copa América' AND g.own_goal = 'FALSE' GROUP BY g.scorer ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q40", "T3", "How many World Cup final-tournament penalty shootouts has Argentina won?",
     "SELECT COUNT(*) FROM shootouts s JOIN results r ON s.date = r.date AND s.home_team = r.home_team AND s.away_team = r.away_team WHERE r.tournament = 'FIFA World Cup' AND s.winner = 'Argentina'"),
    ("q41", "T3", "In which tournament have the most own goals been recorded?",
     "SELECT r.tournament FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE g.own_goal = 'TRUE' GROUP BY r.tournament ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q42", "T3", "How many hat-tricks (three or more goals by one player in one match, excluding own goals) were scored in World Cup final-tournament matches?",
     "SELECT COUNT(*) FROM (SELECT g.date, g.home_team, g.away_team, g.scorer FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'FIFA World Cup' AND g.own_goal = 'FALSE' GROUP BY g.date, g.home_team, g.away_team, g.scorer HAVING COUNT(*) >= 3)"),
    ("q43", "T3", "How many goals were scored in the 90th minute or later in Euro final-tournament matches?",
     "SELECT COUNT(*) FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'UEFA Euro' AND g.minute >= 90"),
    ("q44", "T3", "How many goals has Messi scored in Copa America matches?",
     "SELECT COUNT(*) FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'Copa América' AND g.scorer = 'Lionel Messi' AND g.own_goal = 'FALSE'"),
    ("q45", "T3", "How many penalty shootouts has Italy won at the Euros, excluding qualifiers?",
     "SELECT COUNT(*) FROM shootouts s JOIN results r ON s.date = r.date AND s.home_team = r.home_team AND s.away_team = r.away_team WHERE r.tournament = 'UEFA Euro' AND s.winner = 'Italy'"),

    # ---------------- T4: analytics ----------------
    ("q46", "T4", "Which team has won the most World Cup final-tournament matches?",
     "SELECT team FROM (SELECT home_team AS team FROM results WHERE tournament = 'FIFA World Cup' AND home_score > away_score UNION ALL SELECT away_team FROM results WHERE tournament = 'FIFA World Cup' AND away_score > home_score) GROUP BY team ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q47", "T4", "What percentage of all its matches has Brazil won?",
     "SELECT 100.0 * SUM(CASE WHEN (home_team = 'Brazil' AND home_score > away_score) OR (away_team = 'Brazil' AND away_score > home_score) THEN 1 ELSE 0 END) / COUNT(*) FROM results WHERE home_team = 'Brazil' OR away_team = 'Brazil'"),
    ("q48", "T4", "Which calendar year had the most matches?",
     "SELECT substr(date, 1, 4) FROM results GROUP BY substr(date, 1, 4) ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q49", "T4", "Which team scored the most goals in matches played in 2018?",
     "SELECT team FROM (SELECT home_team AS team, home_score AS goals FROM results WHERE date >= '2018-01-01' AND date < '2019-01-01' UNION ALL SELECT away_team, away_score FROM results WHERE date >= '2018-01-01' AND date < '2019-01-01') GROUP BY team ORDER BY SUM(goals) DESC LIMIT 1"),
    ("q50", "T4", "How many matches has England won by three or more goals?",
     "SELECT COUNT(*) FROM results WHERE (home_team = 'England' AND home_score - away_score >= 3) OR (away_team = 'England' AND away_score - home_score >= 3)"),
    ("q51", "T4", "What is the largest goal difference in any World Cup final-tournament match?",
     "SELECT MAX(ABS(home_score - away_score)) FROM results WHERE tournament = 'FIFA World Cup'"),
    ("q52", "T4", "How many draws have there been between Brazil and Argentina?",
     "SELECT COUNT(*) FROM results WHERE ((home_team = 'Brazil' AND away_team = 'Argentina') OR (home_team = 'Argentina' AND away_team = 'Brazil')) AND home_score = away_score"),
    ("q53", "T4", "Which country has hosted the most World Cup final-tournament matches?",
     "SELECT country FROM results WHERE tournament = 'FIFA World Cup' GROUP BY country ORDER BY COUNT(*) DESC LIMIT 1"),
    ("q54", "T4", "In how many matches played on neutral ground did the team listed as home win?",
     "SELECT COUNT(*) FROM results WHERE neutral = 'TRUE' AND home_score > away_score"),
    ("q55", "T4", "How many matches did Japan win, draw and lose in total? Return three numbers: wins, draws, losses.",
     "SELECT SUM(CASE WHEN (home_team = 'Japan' AND home_score > away_score) OR (away_team = 'Japan' AND away_score > home_score) THEN 1 ELSE 0 END), SUM(CASE WHEN home_score = away_score THEN 1 ELSE 0 END), SUM(CASE WHEN (home_team = 'Japan' AND home_score < away_score) OR (away_team = 'Japan' AND away_score < home_score) THEN 1 ELSE 0 END) FROM results WHERE home_team = 'Japan' OR away_team = 'Japan'"),
]


# Questions whose answer is a tie for first place. Each SQL returns every tied
# answer; a prediction naming any one of them is scored as correct.
TIES = {
    "q39": "WITH c AS (SELECT g.scorer, COUNT(*) n FROM goalscorers g JOIN results r ON g.date = r.date AND g.home_team = r.home_team AND g.away_team = r.away_team WHERE r.tournament = 'Copa América' AND g.own_goal = 'FALSE' GROUP BY g.scorer) SELECT scorer FROM c WHERE n = (SELECT MAX(n) FROM c)",
}
