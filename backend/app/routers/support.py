from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.admin import SupportTicket
from app.models.user import User
from app.schemas.admin import SupportTicketCreate, SupportTicketResponse
from app.utils.security import get_current_user

router = APIRouter()


@router.post("", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
async def create_support_ticket(
    body: SupportTicketCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a support ticket for the authenticated user."""
    ticket = SupportTicket(
        user_id=current_user.id,
        subject=body.subject,
        message=body.message,
        category=body.category,
        priority=body.priority,
        status="open",
    )
    db.add(ticket)
    await db.flush()
    await db.refresh(ticket)
    return SupportTicketResponse(
        id=ticket.id,
        user_id=ticket.user_id,
        user_email=current_user.email,
        subject=ticket.subject,
        message=ticket.message,
        category=ticket.category,
        priority=ticket.priority,
        status=ticket.status,
        admin_notes=ticket.admin_notes,
        assigned_admin_id=ticket.assigned_admin_id,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


@router.get("/my", response_model=list[SupportTicketResponse])
async def list_my_tickets(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List support tickets submitted by the authenticated user."""
    res = await db.execute(
        select(SupportTicket)
        .where(SupportTicket.user_id == current_user.id)
        .order_by(SupportTicket.created_at.desc())
    )
    tickets = res.scalars().all()
    return [
        SupportTicketResponse(
            id=t.id,
            user_id=t.user_id,
            user_email=current_user.email,
            subject=t.subject,
            message=t.message,
            category=t.category,
            priority=t.priority,
            status=t.status,
            admin_notes=t.admin_notes,
            assigned_admin_id=t.assigned_admin_id,
            created_at=t.created_at,
            updated_at=t.updated_at,
        )
        for t in tickets
    ]
