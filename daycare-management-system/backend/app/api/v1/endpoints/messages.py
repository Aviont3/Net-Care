# Center inbox (#39): parent <-> center messaging, staff side
# ============================================
# Every staff member and admin shares one center inbox. Parents write from
# /parent/messages. Replies show the staff member as first name + role only
# (#30). Parents get an email that a message is waiting, never its text.

from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.database import get_db
from app.models.child import Child, ChildParent, Parent
from app.models.communication import Message, MessageThread
from app.models.user import User
from app.services import push
from app.services.custody import portal_allowed
from app.services.email_service import send_email
from app.services.family_comms import parent_email, portal_link, visible_links
from app.services.parent_privacy import caregiver

router = APIRouter()


class ReplyIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=5000)


class NewThreadIn(BaseModel):
    parent_id: UUID
    child_id: Optional[UUID] = None
    subject: str = Field(..., min_length=1, max_length=255)
    body: str = Field(..., min_length=1, max_length=5000)


class ThreadUpdate(BaseModel):
    status: str = Field(..., pattern="^(open|closed)$")


def sender_dict(m: Message, user: Optional[User], for_parent: bool) -> dict:
    if m.sender_role == "parent":
        name = f"{user.first_name} {user.last_name}" if user else "Parent"
        return {"name": name, "role": "parent"}
    if for_parent:
        cg = caregiver(user) or {"first_name": "Staff", "role_title": "Caregiver"}
        return {"name": cg["first_name"], "role": cg["role_title"]}
    return {"name": f"{user.first_name} {user.last_name}" if user else "Staff", "role": m.sender_role}


def thread_summary(
    t: MessageThread,
    parent: Optional[Parent],
    child: Optional[Child],
    for_parent: bool,
    last: Optional[Message] = None,
    message_count: Optional[int] = None,
) -> dict:
    if last is None and message_count is None:
        last = t.messages[-1] if t.messages else None
        message_count = len(t.messages)
    return {
        "id": str(t.id),
        "subject": t.subject,
        "status": t.status,
        "parent_id": str(t.parent_id),
        "parent_name": f"{parent.first_name} {parent.last_name}" if parent and not for_parent else None,
        "child_id": str(t.child_id) if t.child_id else None,
        "child_name": f"{child.first_name} {child.last_name}" if child else None,
        "last_message_at": t.last_message_at.isoformat(),
        "last_message_preview": (last.body[:120] if last else ""),
        "last_sender_role": last.sender_role if last else None,
        "unread": t.parent_unread if for_parent else t.staff_unread,
        "message_count": message_count or 0,
    }


def thread_list_summaries(db: Session, threads, parents, children, for_parent: bool) -> list:
    """Inbox rows without loading every message body in each thread."""
    if not threads:
        return []
    ids = [t.id for t in threads]
    counts = dict(
        db.query(Message.thread_id, func.count(Message.id))
        .filter(Message.thread_id.in_(ids))
        .group_by(Message.thread_id)
        .all()
    )
    latest = (
        db.query(Message.thread_id, func.max(Message.created_at).label("created_at"))
        .filter(Message.thread_id.in_(ids))
        .group_by(Message.thread_id)
        .subquery()
    )
    last_by_thread = {}
    for message in (
        db.query(Message)
        .join(latest, and_(Message.thread_id == latest.c.thread_id, Message.created_at == latest.c.created_at))
        .all()
    ):
        current = last_by_thread.get(message.thread_id)
        if current is None or str(message.id) > str(current.id):
            last_by_thread[message.thread_id] = message
    return [
        thread_summary(
            t,
            parents.get(t.parent_id) if parents else None,
            children.get(t.child_id) if children and t.child_id else None,
            for_parent,
            last=last_by_thread.get(t.id),
            message_count=counts.get(t.id, 0),
        )
        for t in threads
    ]


def thread_detail(db: Session, t: MessageThread, for_parent: bool) -> dict:
    users = {u.id: u for u in db.query(User).filter(User.id.in_({m.sender_id for m in t.messages})).all()} if t.messages else {}
    out = thread_summary(t, db.get(Parent, t.parent_id), db.get(Child, t.child_id) if t.child_id else None, for_parent)
    out["messages"] = [
        {
            "id": str(m.id),
            "body": m.body,
            "sender": sender_dict(m, users.get(m.sender_id), for_parent),
            "from_me": (m.sender_role == "parent") == for_parent,
            "created_at": m.created_at.isoformat(),
            "read_at": m.read_at.isoformat() if m.read_at else None,
        }
        for m in t.messages
    ]
    return out


def mark_read(db: Session, t: MessageThread, reader_is_parent: bool) -> None:
    now = datetime.utcnow()
    changed = False
    for m in t.messages:
        if (m.sender_role == "parent") != reader_is_parent and m.read_at is None:
            m.read_at = now
            changed = True
    if reader_is_parent and t.parent_unread:
        t.parent_unread, changed = False, True
    if not reader_is_parent and t.staff_unread:
        t.staff_unread, changed = False, True
    if changed:
        db.commit()


def _parent_can_see_child(db: Session, parent_id: UUID, child_id: Optional[UUID]) -> bool:
    if child_id is None:
        return True
    link = db.query(ChildParent).filter(ChildParent.parent_id == parent_id, ChildParent.child_id == child_id).first()
    return link is not None and portal_allowed(link)


def _email_parent(db: Session, parent: Parent, t: MessageThread) -> None:
    push.message_to_parent(db, parent, t.id, t.child_id)
    to = parent_email(db, parent)
    if to:
        send_email(db, to, "new_message_parent", {
            "parent_first_name": parent.first_name, "thread_subject": t.subject, "portal_link": portal_link(),
        })


@router.get("/threads")
async def list_threads(
    status_filter: Optional[str] = Query(None, alias="status", pattern="^(open|closed)$"),
    unread_only: bool = Query(False),
    q: Optional[str] = Query(None, max_length=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = db.query(MessageThread)
    if status_filter:
        query = query.filter(MessageThread.status == status_filter)
    if unread_only:
        query = query.filter(MessageThread.staff_unread == True)  # noqa: E712
    if q:
        like = f"%{q.strip()}%"
        query = (
            query.join(Parent, Parent.id == MessageThread.parent_id)
            .filter(or_(
                MessageThread.subject.ilike(like),
                Parent.first_name.ilike(like),
                Parent.last_name.ilike(like),
                MessageThread.id.in_(db.query(Message.thread_id).filter(Message.body.ilike(like))),
            ))
        )
    threads = query.order_by(MessageThread.last_message_at.desc()).limit(200).all()
    parents = {p.id: p for p in db.query(Parent).filter(Parent.id.in_({t.parent_id for t in threads})).all()} if threads else {}
    child_ids = {t.child_id for t in threads if t.child_id}
    children = {c.id: c for c in db.query(Child).filter(Child.id.in_(child_ids)).all()} if child_ids else {}
    return thread_list_summaries(db, threads, parents, children, False)


@router.get("/unread-count")
async def unread_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    n = db.query(func.count(MessageThread.id)).filter(MessageThread.staff_unread == True).scalar() or 0  # noqa: E712
    return {"unread": n}


@router.get("/threads/{thread_id}")
async def get_thread(
    thread_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    t = db.get(MessageThread, thread_id)
    if t is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    mark_read(db, t, reader_is_parent=False)
    return thread_detail(db, t, for_parent=False)


@router.post("/threads/{thread_id}/messages", status_code=status.HTTP_201_CREATED)
async def reply(
    thread_id: UUID,
    body: ReplyIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    t = db.get(MessageThread, thread_id)
    if t is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    parent = db.get(Parent, t.parent_id)
    if not _parent_can_see_child(db, t.parent_id, t.child_id):
        raise HTTPException(status_code=409, detail="This guardian no longer has portal access to this child")
    now = datetime.utcnow()
    db.add(Message(thread_id=t.id, sender_id=current_user.id, sender_role=current_user.role, body=body.body.strip()))
    t.last_message_at = now
    t.parent_unread = True
    t.staff_unread = False
    t.status = "open"
    db.commit()
    db.refresh(t)
    if parent:
        _email_parent(db, parent, t)
    return thread_detail(db, t, for_parent=False)


@router.post("/threads", status_code=status.HTTP_201_CREATED)
async def start_thread(
    body: NewThreadIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Staff start a conversation with a family."""
    parent = db.get(Parent, body.parent_id)
    if parent is None:
        raise HTTPException(status_code=404, detail="Parent not found")
    if parent.user_id is None:
        raise HTTPException(status_code=409, detail="This parent has not activated their portal account yet")
    if not visible_links(db, [parent.id]):
        raise HTTPException(status_code=409, detail="This guardian does not have portal access to any enrolled child")
    if body.child_id and not _parent_can_see_child(db, parent.id, body.child_id):
        raise HTTPException(status_code=409, detail="This guardian does not have portal access to that child")
    now = datetime.utcnow()
    t = MessageThread(parent_id=parent.id, child_id=body.child_id, subject=body.subject.strip(),
                      last_message_at=now, staff_unread=False, parent_unread=True)
    db.add(t)
    db.flush()
    db.add(Message(thread_id=t.id, sender_id=current_user.id, sender_role=current_user.role, body=body.body.strip()))
    db.commit()
    db.refresh(t)
    _email_parent(db, parent, t)
    return thread_detail(db, t, for_parent=False)


@router.patch("/threads/{thread_id}")
async def update_thread(
    thread_id: UUID,
    body: ThreadUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    t = db.get(MessageThread, thread_id)
    if t is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    t.status = body.status
    db.commit()
    db.refresh(t)
    return thread_detail(db, t, for_parent=False)
