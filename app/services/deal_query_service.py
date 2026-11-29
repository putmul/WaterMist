"""Query and search operations for active game deals."""

from decimal import Decimal

from flask import current_app
from sqlalchemy import and_, case, func, not_, or_
from sqlalchemy.orm import aliased, joinedload

from app.extensions import db
from app.models.deal import Deal
from app.models.game import Game, GameProduct, GameTag, PriceHistory
from app.models.store import Store


class DealQueryMixin:
    """Provide deal listing, filtering, search, and read-only lookup methods."""

    @staticmethod
    def _idr_price_expression():
        rates = current_app.config.get("PRICE_EXCHANGE_RATES", {})
        idr_rate = Decimal(str(rates.get("IDR", 1)))
        converted = {
            str(currency).upper(): Deal.sale_price * (Decimal(str(rate)) / idr_rate)
            for currency, rate in rates.items()
            if rate and idr_rate
        }
        return case(
            converted,
            value=func.upper(GameProduct.currency),
            else_=None,
        )

    def list_active_deals(self, filters=None):
        filters = filters or {}
        stmt = (
            db.select(Deal)
            .join(Deal.game_product)
            .join(GameProduct.game)
            .join(GameProduct.store)
            .where(Deal.is_active.is_(True))
            .options(
                joinedload(Deal.game_product).joinedload(GameProduct.game),
                joinedload(Deal.game_product).joinedload(GameProduct.store),
            )
        )
        steam_deal = aliased(Deal)
        steam_product = aliased(GameProduct)
        steam_store = aliased(Store)
        steam_deal_exists = (
            db.select(steam_deal.id)
            .join(steam_product, steam_deal.game_product_id == steam_product.id)
            .join(steam_store, steam_product.store_id == steam_store.id)
            .where(
                steam_product.game_id == GameProduct.game_id,
                func.lower(steam_store.name) == "steam",
                steam_deal.source == "steam_scraper",
                steam_deal.is_active.is_(True),
            )
            .exists()
        )
        stmt = stmt.where(
            not_(
                and_(
                    Deal.source == "cheapshark",
                    func.lower(Store.name) == "steam",
                    steam_deal_exists,
                )
            )
        )
        nsfw_keywords = current_app.config.get("NSFW_BLACKLIST", ())
        if nsfw_keywords:
            nsfw_tag_exists = (
                db.select(GameTag.id)
                .where(
                    GameTag.game_id == Game.id,
                    or_(
                        *(
                            func.lower(GameTag.tag).like(
                                f"%{keyword.casefold()}%"
                            )
                            for keyword in nsfw_keywords
                            if keyword
                        )
                    ),
                )
                .exists()
            )
            stmt = stmt.where(not_(nsfw_tag_exists))
        if filters.get("q"):
            stmt = stmt.where(Game.name.ilike(f"%{filters['q']}%"))
        for token in filters.get("name_tokens", ()):
            if token:
                stmt = stmt.where(Game.name.ilike(f"%{token}%"))
        if filters.get("store"):
            stmt = stmt.where(Store.name == filters["store"])
        if filters.get("min_discount") is not None:
            stmt = stmt.where(Deal.discount_percent >= filters["min_discount"])
        if filters.get("max_discount") is not None:
            stmt = stmt.where(Deal.discount_percent <= filters["max_discount"])
        idr_price = self._idr_price_expression()
        if filters.get("min_price") is not None:
            stmt = stmt.where(idr_price.is_not(None), idr_price >= filters["min_price"])
        if filters.get("max_price") is not None:
            stmt = stmt.where(idr_price.is_not(None), idr_price <= filters["max_price"])
        if filters.get("currency"):
            stmt = stmt.where(GameProduct.currency == filters["currency"])

        # Keep one representative offer per game in listing/search results;
        # the detail page still exposes all active store offers.
        game_rank = func.row_number().over(
            partition_by=Game.id,
            order_by=(
                idr_price.is_(None).asc(),
                idr_price.asc(),
                case((Deal.source == "steam_scraper", 0), else_=1),
                Deal.id.asc(),
            ),
        ).label("game_rank")
        ranked_ids = (
            stmt.with_only_columns(Deal.id, game_rank).order_by(None).subquery()
        )
        stmt = stmt.where(
            Deal.id.in_(
                db.select(ranked_ids.c.id).where(ranked_ids.c.game_rank == 1)
            )
        )

        sort = filters.get("sort", "discount")
        if sort == "price":
            stmt = stmt.order_by(
                idr_price.is_(None).asc(), idr_price.asc(), Game.name.asc()
            )
        elif sort == "name":
            stmt = stmt.order_by(Game.name.asc(), Deal.sale_price.asc())
        elif sort == "store":
            stmt = stmt.order_by(Store.name.asc(), Game.name.asc())
        elif sort == "popularity":
            # Review count is the popularity signal currently available on Game.
            # Put games without review metadata after games with a known count.
            stmt = stmt.order_by(
                Game.steam_rating_count.is_(None),
                Game.steam_rating_count.desc(),
                Game.name.asc(),
            )
        else:
            stmt = stmt.order_by(Deal.discount_percent.desc(), Game.name.asc())
        return stmt

    def search_by_name(self, filters=None):
        """Return active deals ranked by literal game-name relevance."""
        filters = dict(filters or {})
        query = (filters.get("q") or "").strip()
        if not query:
            return []

        stmt = self._literal_search_statement(filters)
        return db.session.scalars(stmt).unique().all()

    def _literal_search_statement(self, filters):
        query = (filters.get("q") or "").strip()
        stmt = self.list_active_deals(filters)
        has_matches = db.session.execute(
            stmt.order_by(None).limit(1)
        ).first()
        if not has_matches:
            tokens = tuple(dict.fromkeys(query.split()))
            if len(tokens) > 1:
                token_filters = dict(filters)
                token_filters["q"] = ""
                token_filters["name_tokens"] = tokens
                stmt = self.list_active_deals(token_filters)

        name = func.lower(Game.name)
        normalized_query = query.casefold()
        relevance = case(
            (name == normalized_query, 0),
            (name.like(f"{normalized_query}%"), 1),
            (name.like(f"%{normalized_query}%"), 2),
            else_=3,
        )
        sort = filters.get("sort", "relevance")
        if sort == "price":
            secondary = (Deal.sale_price.asc(), Game.name.asc())
        elif sort == "discount":
            secondary = (Deal.discount_percent.desc(), Game.name.asc())
        elif sort == "store":
            secondary = (func.lower(Store.name).asc(), Game.name.asc())
        elif sort == "popularity":
            secondary = (
                Game.steam_rating_count.is_(None),
                Game.steam_rating_count.desc(),
                Game.name.asc(),
            )
        else:
            secondary = (Game.name.asc(), Deal.sale_price.asc())
        return stmt.order_by(None).order_by(relevance, *secondary)

    def paginate_search_by_name(self, filters, page, per_page):
        stmt = self._literal_search_statement(filters)
        total = db.session.scalar(
            db.select(func.count()).select_from(stmt.order_by(None).subquery())
        ) or 0
        pages = max((total + per_page - 1) // per_page, 1)
        page = min(max(page, 1), pages)
        items = db.session.scalars(
            stmt.offset((page - 1) * per_page).limit(per_page)
        ).unique().all()
        from app.services.semantic_search_service import SearchPagination

        return SearchPagination(items, page, per_page, total)

    def literal_game_ids(self, filters):
        stmt = self._literal_search_statement(filters)
        return db.session.scalars(
            stmt.with_only_columns(Game.id).distinct().order_by(None)
        ).unique().all()

    @staticmethod
    def stores_with_active_deals():
        return (
            Store.query.join(GameProduct, Store.id == GameProduct.store_id)
            .join(Deal, GameProduct.id == Deal.game_product_id)
            .filter(Deal.is_active.is_(True))
            .distinct()
            .order_by(Store.name.asc())
            .all()
        )

    @staticmethod
    def get_active_deals_for_game(game_id):
        """Return current, UI-visible deals for a Game Detail page."""
        deals = (
            Deal.query.join(GameProduct)
            .filter(GameProduct.game_id == game_id, Deal.is_active.is_(True))
            .join(GameProduct.store)
            .order_by(Deal.sale_price.asc())
            .all()
        )
        has_steam_scraper = any(
            deal.source == "steam_scraper"
            and deal.game_product.store.name.casefold() == "steam"
            for deal in deals
        )
        if not has_steam_scraper:
            return deals
        return [
            deal
            for deal in deals
            if not (
                deal.source == "cheapshark"
                and deal.game_product.store.name.casefold() == "steam"
            )
        ]

    @staticmethod
    def get_price_history(game_product_id):
        return PriceHistory.query.filter_by(game_product_id=game_product_id).order_by(
            PriceHistory.recorded_date.asc()
        ).all()

    @staticmethod
    def last_updated():
        return db.session.scalar(
            db.select(func.max(Deal.fetched_at)).where(Deal.is_active.is_(True))
        )
