from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from plotlot.storage.model_base import Base


class PortfolioEntry(Base):
    __tablename__ = "portfolio_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    user_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    address: Mapped[str] = mapped_column(String, nullable=False)
    municipality: Mapped[str] = mapped_column(String, nullable=False)
    county: Mapped[str] = mapped_column(String, nullable=False)
    zoning_district: Mapped[str | None] = mapped_column(String, nullable=True)
    report_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class ReportCache(Base):
    __tablename__ = "report_cache"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "address_normalized",
            "analysis_type",
            name="uq_report_cache_tenant_key",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    address: Mapped[str] = mapped_column(String, nullable=False, index=True)
    address_normalized: Mapped[str] = mapped_column(String, nullable=False)
    analysis_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="residential"
    )
    report_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    # Canonical parcel identity ("ca:sandiego:1461216100"), when the resolved
    # report carried a parcel number. Nullable because a report can complete
    # without one, and because every row written before this column existed has
    # none. The address remains the fallback key, never the primary one.
    parcel_key: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    hit_count: Mapped[int] = mapped_column(Integer, default=0)


class ParcelAlias(Base):
    """Which spellings of an address resolved to which parcel.

    The bridge between how a caller writes an address and what the parcel
    actually is. A caller arrives with text; this says whether that exact text
    has been resolved before, and to what.

    A novel spelling still costs one pipeline run — nothing can know two strings
    name the same parcel before resolving one of them — but the run then lands on
    the EXISTING report for that parcel instead of forking a second, divergent
    one. That fork is the bug: comps, terrain and extraction are not perfectly
    deterministic, so two reports for one parcel can disagree, and the caller has
    no way to tell which is current.
    """

    __tablename__ = "parcel_aliases"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "address_normalized",
            name="uq_parcel_alias_tenant_address",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    address_normalized: Mapped[str] = mapped_column(String(500), nullable=False)
    #: The spelling exactly as the caller sent it, for support and audit. Never a key.
    address_raw: Mapped[str] = mapped_column(String(500), nullable=False)
    parcel_key: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ExternalRecord(Base):
    """Crosswalk between a customer system's identifier and a PlotLot parcel.

    A customer's CRM calls a deal ``OPP-4417``; we call the parcel
    ``ca:sandiego:1461216100``. Neither side should have to adopt the other's
    identifier, and — the point of this table — neither should have to re-derive
    the mapping from an address string that either of them might reformat.

    Without it, an integration's only way to correlate a result with the record
    it sent is the address it sent, which puts the whole integration back on the
    identity that does not survive a reformat.

    ``source_system`` is part of the key because two customers' CRMs both emit
    ``OPP-4417``; workspace scoping separates the customers, this separates a
    single customer's several connected systems.
    """

    __tablename__ = "external_records"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "external_key",
            name="uq_external_record_tenant_key",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    #: "salesforce:opp-4417" — namespaced, from `identity.external_record_key`.
    external_key: Mapped[str] = mapped_column(String(300), nullable=False)
    source_system: Mapped[str] = mapped_column(String(100), nullable=False)
    external_id: Mapped[str] = mapped_column(String(200), nullable=False)
    parcel_key: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    #: The address the customer sent, kept for support ("why did OPP-4417 map
    #: here?"). Deliberately NOT a lookup key — that is what this table replaces.
    source_address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ConnectorCredential(Base):
    __tablename__ = "connector_credentials"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "session_id",
            name="uq_connector_credentials_tenant_session",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    smtp_host: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_port: Mapped[int] = mapped_column(Integer, nullable=False, default=587)
    smtp_username: Mapped[str] = mapped_column(String(255), nullable=False)
    smtp_password_enc: Mapped[str] = mapped_column(Text, nullable=False)
    from_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    daily_send_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    send_count_reset_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
