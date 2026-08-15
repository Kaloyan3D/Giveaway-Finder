from __future__ import annotations

import re

from ..models import SearchResult


CAMPAIGN_INTENT = re.compile(
    r"(?:giveaway|contest|promotion|campaign|prize|enter\b|participat|chance to win|"
    r"\u0438\u0433\u0440\u0430 \u0441 \u043d\u0430\u0433\u0440\u0430\u0434\u0438|\u0441\u043f\u0435\u0447\u0435\u043b\u0438|\u0443\u0447\u0430\u0441\u0442\u0432\u0430\u0439|\u0442\u043e\u043c\u0431\u043e\u043b\u0430|\u043d\u0430\u0433\u0440\u0430\u0434\u0430)",
    re.I,
)
CAMPAIGN_PATH = re.compile(r"/(?:promo(?:tion)?|campaign|contest|giveaway|win|specheli|nagrada|tombola|igra)(?:[/_.-]|$)", re.I)
INFRASTRUCTURE_INTENT = re.compile(
    r"(?:comment picker|winner picker|random picker|giveaway (?:app|generator|software|tool|template)|"
    r"contest (?:app|management|software)|create (?:a )?giveaway|run (?:a )?giveaway|giveaway directory|"
    r"upcoming giveaways|background vectors?|stock (?:photo|vector)|free games?|browser games?|"
    r"\u0438\u0437\u0431\u043e\u0440 \u043d\u0430 \u043f\u043e\u0431\u0435\u0434\u0438\u0442\u0435\u043b|\u0433\u0435\u043d\u0435\u0440\u0430\u0442\u043e\u0440 \u0437\u0430 \u0442\u043e\u043c\u0431\u043e\u043b\u0430)",
    re.I,
)


def search_result_expansion_worthy(result: SearchResult) -> bool:
    """Decide whether a direct search hit should trigger broad domain discovery."""
    text = f"{result.title}\n{result.snippet}\n{result.url}"
    if INFRASTRUCTURE_INTENT.search(text):
        return False
    score = 0
    if CAMPAIGN_PATH.search(result.url):
        score += 2
    if CAMPAIGN_INTENT.search(result.title):
        score += 1
    if CAMPAIGN_INTENT.search(result.snippet):
        score += 1
    return score >= 2


def domain_expansion_budget(pages_checked: int, giveaways_found: int, default_budget: int) -> int:
    """Return a crawl-expansion budget without blocking direct search hits."""
    default_budget = max(1, default_budget)
    if pages_checked >= 20 and giveaways_found == 0:
        return min(3, default_budget)
    if pages_checked >= 50 and giveaways_found / pages_checked < 0.01:
        return min(5, default_budget)
    if pages_checked and giveaways_found / pages_checked >= 0.05:
        return default_budget
    return min(12, default_budget)
