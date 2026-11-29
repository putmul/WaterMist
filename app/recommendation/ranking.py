"""Candidate filtering and explainable recommendation ranking."""

from app.recommendation.scoring import (
    calculate_novelty_score,
    calculate_personalized_score,
    calculate_popularity_score,
    calculate_quality_score,
)
from app.recommendation.similarity import cosine_similarity, game_feature_vector


def rank_games(
    games,
    profile,
    owned_game_ids=None,
    dismissed_game_ids=None,
    limit=20,
    hidden_gem_config=None,
):
    """Return scored game dictionaries for both recommendation categories."""
    owned = set(owned_game_ids or ())
    dismissed = set(dismissed_game_ids or ())
    candidates = []
    excluded_owned = 0
    excluded_dismissed = 0
    for game in games:
        if game.id in owned:
            excluded_owned += 1
        elif game.id in dismissed:
            excluded_dismissed += 1
        else:
            candidates.append(game)
    max_reviews = max(
        (game.steam_rating_count or 0 for game in candidates), default=0
    )
    hidden_gem_config = dict(hidden_gem_config or {})
    min_fit = float(hidden_gem_config.get("min_fit", 0.05))
    has_profile = bool(profile)
    scored = []
    diagnostics = {
        "input_candidate_count": (
            len(candidates) + excluded_owned + excluded_dismissed
        ),
        "candidate_count": len(candidates),
        "excluded_owned": excluded_owned,
        "excluded_dismissed": excluded_dismissed,
        "missing_rating": 0,
        "rating_below_minimum": 0,
        "rating_above_maximum": 0,
        "missing_review_count": 0,
        "review_count_below_minimum": 0,
        "review_count_above_maximum": 0,
        "popularity_above_maximum": 0,
        "eligible_hidden_gems": 0,
        "eligible_without_game_features": 0,
        "eligible_but_below_profile_fit": 0,
    }
    min_rating = float(hidden_gem_config.get("min_rating_percent", 80))
    min_reviews = int(hidden_gem_config.get("min_reviews", 25))
    max_reviews_allowed = int(hidden_gem_config.get("max_reviews", 10000))
    max_popularity = float(hidden_gem_config.get("max_popularity_score", 0.40))
    for game in candidates:
        popularity = calculate_popularity_score(game.steam_rating_count, max_reviews)
        quality = calculate_quality_score(
            game.steam_rating_percent, game.steam_rating_count
        )
        fit = cosine_similarity(profile, game_feature_vector(game))
        scored.append(
            {
                "game": game,
                "fit_score": fit,
                "quality_score": quality,
                "popularity_score": popularity,
                "novelty_score": calculate_novelty_score(popularity),
                "popular_score": calculate_personalized_score(
                    fit, quality, popularity, "popular"
                ),
                "hidden_gem_score": calculate_personalized_score(
                    fit,
                    quality,
                    popularity,
                    "hidden_gem" if has_profile else "hidden_gem_generic",
                ),
                "has_game_features": bool(game_feature_vector(game)),
            }
        )

    popular = sorted(
        scored, key=lambda item: item["popular_score"], reverse=True
    )[:limit]
    hidden_candidates = []
    for item in scored:
        game = item["game"]
        rating = game.steam_rating_percent
        reviews = game.steam_rating_count
        popularity = item["popularity_score"]

        # Count the first failed eligibility check for an actionable audit.
        if rating is None:
            diagnostics["missing_rating"] += 1
        elif float(rating) < min_rating:
            diagnostics["rating_below_minimum"] += 1
        elif float(rating) > 100:
            diagnostics["rating_above_maximum"] += 1
        elif reviews is None:
            diagnostics["missing_review_count"] += 1
        elif int(reviews) < min_reviews:
            diagnostics["review_count_below_minimum"] += 1
        elif int(reviews) > max_reviews_allowed:
            diagnostics["review_count_above_maximum"] += 1
        elif popularity > max_popularity:
            diagnostics["popularity_above_maximum"] += 1
        else:
            diagnostics["eligible_hidden_gems"] += 1
            if not item["has_game_features"]:
                diagnostics["eligible_without_game_features"] += 1
            hidden_candidates.append(item)

    personalized_candidates = [
        item
        for item in hidden_candidates
        if not has_profile or item["fit_score"] >= min_fit
    ]
    diagnostics["eligible_but_below_profile_fit"] = (
        len(hidden_candidates) - len(personalized_candidates)
    )

    if personalized_candidates:
        hidden_candidates = personalized_candidates
        hidden_gem_mode = "personalized" if has_profile else "general"
    elif has_profile and hidden_candidates:
        # Keep the profile filter when it can produce results; otherwise show
        # eligible gems generally instead of leaving the category empty.
        hidden_gem_mode = "general_fallback"
        for item in hidden_candidates:
            item["hidden_gem_score"] = calculate_personalized_score(
                item["fit_score"],
                item["quality_score"],
                item["popularity_score"],
                "hidden_gem_generic",
            )
    else:
        hidden_gem_mode = "general"

    hidden = sorted(
        hidden_candidates, key=lambda item: item["hidden_gem_score"], reverse=True
    )[:limit]
    return {
        "popular": popular,
        "hidden_gem": hidden,
        "hidden_gem_mode": hidden_gem_mode,
        "hidden_gem_diagnostics": diagnostics,
        "max_reviews": max_reviews,
    }


__all__ = ["rank_games"]
