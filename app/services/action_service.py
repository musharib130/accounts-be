from uuid import UUID

from sqlmodel import Session, select, desc, func

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.action import Action
from app.models.action_version import ActionVersion
from app.schemas.action import ActionCreateRequest, ActionDefinition, VersionCreateRequest
from app.services.definition_validator import validate_definition


def create_action(db: Session, request: ActionCreateRequest, user_id: UUID) -> Action:
    existing = db.exec(select(Action).where(Action.name == request.name)).first()
    if existing:
        raise ConflictException(detail="Action name already exists")

    validate_definition(request.definition, db)

    action = Action(name=request.name, description=request.description, created_by=user_id)
    db.add(action)
    db.flush()

    version = ActionVersion(
        action_id=action.id,
        version_number=1,
        definition_json=request.definition.model_dump(),
        is_active=True,
    )
    db.add(version)
    db.flush()

    action.active_version_id = version.id
    db.add(action)
    db.commit()
    db.refresh(action)
    return action


def get_action(db: Session, action_id: UUID) -> Action:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    return action


def get_actions(
    db: Session,
    include_archived: bool = False,
    skip: int = 0,
    limit: int = 100,
) -> list[Action]:
    query = select(Action)
    if not include_archived:
        query = query.where(Action.is_archived == False)
    query = query.offset(skip).limit(limit).order_by(Action.name)
    return db.exec(query).all()


def create_version(db: Session, action_id: UUID, request: VersionCreateRequest) -> ActionVersion:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    if action.is_archived:
        raise BadRequestException(detail="Cannot add version to archived action")

    validate_definition(request.definition, db)

    max_version: int | None = db.exec(
        select(func.max(ActionVersion.version_number)).where(
            ActionVersion.action_id == action_id
        )
    ).one()
    next_version = (max_version or 0) + 1

    current_active = db.exec(
        select(ActionVersion).where(
            ActionVersion.action_id == action_id,
            ActionVersion.is_active == True,
        )
    ).first()
    if current_active:
        current_active.is_active = False
        db.add(current_active)

    version = ActionVersion(
        action_id=action_id,
        version_number=next_version,
        definition_json=request.definition.model_dump(),
        is_active=True,
    )
    db.add(version)
    db.flush()

    action.active_version_id = version.id
    db.add(action)
    db.commit()
    db.refresh(version)
    return version


def get_active_version(db: Session, action_id: UUID) -> ActionVersion:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")

    version = db.exec(
        select(ActionVersion).where(
            ActionVersion.action_id == action_id,
            ActionVersion.is_active == True,
        )
    ).first()
    if not version:
        raise NotFoundException(detail="No active version found for this action")
    return version


def activate_version(db: Session, action_id: UUID, version_id: UUID) -> ActionVersion:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")

    version = db.get(ActionVersion, version_id)
    if not version or version.action_id != action_id:
        raise NotFoundException(detail="Version not found")

    if version.is_active:
        return version

    current_active = db.exec(
        select(ActionVersion).where(
            ActionVersion.action_id == action_id,
            ActionVersion.is_active == True,
        )
    ).first()
    if current_active:
        current_active.is_active = False
        db.add(current_active)

    version.is_active = True
    db.add(version)

    action.active_version_id = version.id
    db.add(action)
    db.commit()
    db.refresh(version)
    return version


def archive_action(db: Session, action_id: UUID) -> Action:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    if action.is_archived:
        raise BadRequestException(detail="Action is already archived")
    action.is_archived = True
    db.add(action)
    db.commit()
    db.refresh(action)
    return action


def restore_action(db: Session, action_id: UUID) -> Action:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    if not action.is_archived:
        raise BadRequestException(detail="Action is not archived")
    action.is_archived = False
    db.add(action)
    db.commit()
    db.refresh(action)
    return action
