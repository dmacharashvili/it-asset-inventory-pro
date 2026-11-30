"""/locations and /departments - organisation structure."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_current_active_user, require_manager_or_above
from app.database import get_db
from app.models import Department, Location, User
from app.schemas.asset import LocationIn, LocationOut
from app.schemas.user import DepartmentIn, DepartmentOut
from app.services.audit_service import log_action

router = APIRouter(tags=["Locations & Departments"])


# ---------- Locations ----------
@router.get("/locations", response_model=list[LocationOut])
def list_locations(db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Flat list of active locations."""
    return db.scalars(select(Location).where(Location.is_active.is_(True)).order_by(Location.name)).all()


@router.get("/locations/tree")
def location_tree(db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Nested tree: site -> building -> floor -> room."""
    rows = db.scalars(select(Location).where(Location.is_active.is_(True)).order_by(Location.name)).all()
    nodes = {r.id: {**LocationOut.model_validate(r).model_dump(), "children": []} for r in rows}
    roots = []
    for node in nodes.values():
        parent = nodes.get(node["parent_id"])
        (parent["children"] if parent else roots).append(node)
    return roots


@router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(data: LocationIn, db: Session = Depends(get_db), user: User = Depends(require_manager_or_above)):
    """Create location."""
    if data.parent_id and not db.get(Location, data.parent_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Parent location not found")
    loc = Location(**data.model_dump())
    db.add(loc)
    db.flush()
    log_action(db, user.id, "create", "location", loc.id)
    db.commit()
    return loc


@router.put("/locations/{location_id}", response_model=LocationOut)
def update_location(location_id: int, data: LocationIn, db: Session = Depends(get_db),
                    user: User = Depends(require_manager_or_above)):
    """Update location (or deactivate with is_active=false)."""
    loc = db.get(Location, location_id)
    if not loc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Location not found")
    if data.parent_id == location_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Location cannot be its own parent")
    for k, v in data.model_dump().items():
        setattr(loc, k, v)
    log_action(db, user.id, "update", "location", loc.id)
    db.commit()
    return loc


# ---------- Departments ----------
@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(db: Session = Depends(get_db), _: User = Depends(get_current_active_user)):
    """Active departments."""
    return db.scalars(select(Department).where(Department.is_active.is_(True)).order_by(Department.name)).all()


@router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(data: DepartmentIn, db: Session = Depends(get_db),
                      user: User = Depends(require_manager_or_above)):
    """Create department (unique name)."""
    if db.scalar(select(Department).where(Department.name == data.name)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Department already exists")
    dep = Department(**data.model_dump())
    db.add(dep)
    db.flush()
    log_action(db, user.id, "create", "department", dep.id)
    db.commit()
    return dep


@router.put("/departments/{department_id}", response_model=DepartmentOut)
def update_department(department_id: int, data: DepartmentIn, db: Session = Depends(get_db),
                      user: User = Depends(require_manager_or_above)):
    """Update department."""
    dep = db.get(Department, department_id)
    if not dep:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    for k, v in data.model_dump().items():
        setattr(dep, k, v)
    db.commit()
    return dep
