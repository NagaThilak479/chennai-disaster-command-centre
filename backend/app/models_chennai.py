"""Additive SQLite models for Chennai Master Geospatial Data Integration.

Matches the existing SQLite schema for all 13 `chennai_*` tables and stores
complete provenance, GCC/CMA boundary scope, license, and verification status.
"""

from __future__ import annotations

import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import declared_attr

from app.database import Base


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class _ChennaiFeatureMixin:
    @declared_attr
    def __table_args__(cls):  # noqa: N805
        return (
            Index(f"ix_{cls.__tablename__}_scope_lat_lng", "boundary_scope", "latitude", "longitude"),
            Index(f"ix_{cls.__tablename__}_scope_zone", "boundary_scope", "zone"),
            Index(f"ix_{cls.__tablename__}_dist_cat", "district", "category"),
        )

    id = Column(Integer, primary_key=True, index=True)
    geo_id = Column(String, unique=True, nullable=False, index=True)
    facility_id = Column(String, nullable=True, index=True)
    name = Column(String, nullable=False, index=True)
    alt_names = Column(Text, nullable=True)
    address = Column(String, nullable=True)
    latitude = Column(Float, nullable=False, index=True)
    longitude = Column(Float, nullable=False, index=True)
    district = Column(String, nullable=True, index=True)
    taluk = Column(String, nullable=True, index=True)
    locality = Column(String, nullable=True, index=True)
    admin_boundary_id = Column(String, nullable=True, index=True)
    zone = Column(String, nullable=True, index=True)
    ward = Column(String, nullable=True, index=True)
    boundary_scope = Column(String, default="GCC", nullable=False, index=True)  # GCC | CMA_OUTSIDE_GCC | CMA
    category = Column(String, nullable=True, index=True)
    subcategory = Column(String, nullable=True, index=True)
    geometry_type = Column(String, default="Point", nullable=False)
    geometry_json = Column(Text, nullable=True)

    source = Column(String, nullable=False)
    source_record_id = Column(String, nullable=True, index=True)
    license = Column(String, nullable=False)
    collection_date = Column(String, nullable=True)
    last_verified_date = Column(String, nullable=True)
    data_classification = Column(String, nullable=False, index=True)
    verification_status = Column(String, nullable=False, index=True)
    imported_at = Column(DateTime(timezone=True), default=_utcnow)


class ChennaiZone(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_zones"

    zone_no = Column(String, nullable=True, index=True)


class ChennaiWard(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_wards"

    ward_no = Column(String, nullable=True, index=True)
    zone_no = Column(String, nullable=True, index=True)
    area_deg2 = Column(Float, nullable=True)


class ChennaiLocality(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_localities"


class ChennaiSchool(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_schools"

    student_count = Column(Integer, nullable=True)  # Kept NULL unless verified by UDISE+/TN-EMIS
    management_type = Column(String, nullable=True)


class ChennaiRoad(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_roads"

    oneway = Column(String, nullable=True)


class ChennaiHospital(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_hospitals"


class ChennaiFireStation(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_fire_stations"


class ChennaiPoliceStation(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_police_stations"


class ChennaiWaterbody(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_waterbodies"


class ChennaiDrain(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_drains"


class ChennaiFloodZone(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_flood_zones"

    flood_event_year = Column(Integer, nullable=True)
    hazard_level = Column(String, nullable=True)
    is_official_flood_data = Column(Boolean, default=True, nullable=False)


class ChennaiShelter(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_shelters"

    capacity = Column(Integer, nullable=True)


class ChennaiPark(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_parks"


class ChennaiGovernmentBuilding(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_government_buildings"


class ChennaiPublicGatheringVenue(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_public_gathering_venues"

    venue_type = Column(String, nullable=True, index=True)
    capacity = Column(Integer, nullable=True)  # Kept NULL unless reliably provided; never invented or equated with live occupancy
    operating_status = Column(String, nullable=True)
    access_info = Column(String, nullable=True)
    capacity_source_note = Column(String, nullable=True)


class ChennaiTransportHub(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_transport_hubs"

    transit_mode = Column(String, nullable=True, index=True)
    operator_name = Column(String, nullable=True)
    access_info = Column(String, nullable=True)


class ChennaiIndustrialUtility(Base, _ChennaiFeatureMixin):
    __tablename__ = "chennai_industrial_utilities"

    hazard_classification = Column(String, nullable=True)
    operator_name = Column(String, nullable=True)
    voltage_or_capacity_info = Column(String, nullable=True)
