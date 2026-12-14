"""Fixed league registry. Each source must pass the full season quality gate."""
LEAGUES = (
    ("pl", "Premier League", 380, 20),
    ("bl1", "Bundesliga", 306, 18),
    ("bl2", "2. Bundesliga", 306, 18),
    ("bl3", "3. Liga", 380, 20),
    ("ERE", "Eredivisie", 306, 18),
)
NAMES={slug:name for slug,name,_,_ in LEAGUES}
