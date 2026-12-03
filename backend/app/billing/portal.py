from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiProblem
from app.db.models import StripeCustomerMapping, User

from .stripe_client import StripeClient, StripeClientError


def create_portal(db: Session, settings: Settings, user: User) -> str:
    if not settings.stripe_enabled:
        raise ApiProblem("stripe_disabled", 503)
    if not settings.stripe_account_id:
        raise ApiProblem("stripe_account_unconfigured", 503)
    mapping = db.scalar(
        select(StripeCustomerMapping).where(
            StripeCustomerMapping.user_id == user.id,
            StripeCustomerMapping.stripe_account_id == settings.stripe_account_id,
            StripeCustomerMapping.creation_status == "ready",
        )
    )
    if mapping is None or not mapping.stripe_customer_id:
        raise ApiProblem("stripe_customer_missing", 409)
    customer_id = mapping.stripe_customer_id
    db.rollback()
    try:
        gateway = StripeClient(settings)
        account = gateway.account()
        customer = gateway.retrieve_customer(customer_id)
        if (
            account.get("id") != settings.stripe_account_id
            or account.get("object") != "account"
            or account.get("livemode") is not False
            or customer.get("id") != customer_id
            or customer.get("livemode") is not False
            or customer.get("object") != "customer"
            or customer.get("deleted")
        ):
            raise ApiProblem("stripe_resource_invalid", 503)
        result = gateway.create_portal_session(
            {
                "customer": customer_id,
                "return_url": f"{settings.frontend_base_url}/pricing",
            }
        )
        url = result.get("url")
        parsed = urlparse(url) if isinstance(url, str) else None
        if (
            result.get("object") != "billing_portal.session"
            or not isinstance(result.get("id"), str)
            or result.get("livemode") is not False
            or result.get("customer") != customer_id
            or parsed is None
            or parsed.scheme != "https"
            or parsed.hostname != "billing.stripe.com"
            or parsed.port is not None
            or parsed.username
            or parsed.password
            or not parsed.path
        ):
            raise ApiProblem("portal_url_invalid", 503)
        return url
    except (StripeClientError, ValueError):
        raise ApiProblem("stripe_unavailable", 503) from None
