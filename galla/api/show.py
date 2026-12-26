"""Desk results to API shapes, in the shop's language."""
from collections.abc import Iterable
from datetime import date, datetime
from uuid import UUID

from ..core.dates import INDIA
from ..core.entries import moves_money
from ..core.phrase import Phrase, phrase
from ..core.plan import Ask, Pay, Plan
from ..desk import Card, plan_phrases, quiet, todo_phrases, was_phrase, why
from ..say import Lang, Spoken, say, show, show_date, weekday
from ..store.shop import Row
from ..understand.lines import EntryLine
from . import schemas as s


def spoken(phrases: Iterable[Phrase], lang: Lang) -> Spoken:
    return say(lang, *phrases)


def card(c: Card, lang: Lang) -> s.CardOut:
    question = None
    if c.question:
        options = [s.OptionOut(value=o.value, label=show(o.label, lang)) for o in c.question.options]
        question = s.QuestionOut(id=c.question.id, text=show(c.question.ask, lang), options=options)
    lines = []
    for view in c.lines:
        line = view.line
        moves = isinstance(line, EntryLine) and line.type is not None and moves_money(line.type, line.refunded)
        lines.append(
            s.LineOut(
                kind=line.kind,
                title=show(view.title, lang),
                amount=view.amount,
                pot=line.pot.value if isinstance(line, EntryLine) and moves and not c.removes else None,
                notes=[show(n, lang) for n in view.notes],
                after=show(view.after, lang) if view.after else None,
            )
        )
    return s.CardOut(
        id=c.id, version=c.version, words=c.words, lines=lines, question=question,
        warnings=[show(w, lang) for w in c.warnings], goods=list(c.goods), removes=c.removes,
        say=spoken(c.read_aloud, lang),
    )


def plan(p: Plan, usual: int | None, lang: Lang) -> s.PlanOut:
    tasks = []
    for task in p.tasks:
        if isinstance(task, Ask):
            reason = show(why(task), lang)
            tasks.append(s.TaskOut(kind="ask", id=task.party_id, name=task.name, amount=task.amount, quantity=None, why=reason))
        elif isinstance(task, Pay):
            reason = show(phrase("why_pay", day=task.day), lang)
            tasks.append(s.TaskOut(kind="pay", id=task.party_id, name=task.name, amount=task.amount, quantity=None, why=reason))
        else:
            reason = show(phrase("why_order"), lang)
            tasks.append(
                s.TaskOut(kind="order", id=task.item_id, name=task.name, amount=None, quantity=task.quantity, why=reason)
            )
    shares = [[s.Share(id=x.party_id, name=x.name, amount=x.amount) for x in side] for side in (p.gets, p.pays)]
    return s.PlanOut(
        gets=shares[0], pays=shares[1], usual=usual,
        for_day=show_date(p.for_day, lang), will_get=p.will_get, to_pay=p.to_pay, keep_aside=p.keep_aside,
        in_hand=p.in_hand, gap=p.gap, covered=p.covered, bank_known=p.bank_known, say=spoken(plan_phrases(p), lang),
        todo=spoken(todo_phrases(p), lang).text, tasks=tasks,
    )


def person(row: Row, today: date) -> s.PersonOut:
    return s.PersonOut(
        id=row["id"], name=row["name"], detail=row["detail"], balance=int(row["balance"]), dont_remind=quiet(row, today),
        dont_remind_until=row["dont_remind_until"],
    )


def entry(row: Row, lang: Lang) -> s.EntryOut:
    now, was = (row["type"], row["name"], row["amount"]), (row["was_type"], row["was_name"], row["was_amount"])
    return s.EntryOut(
        id=row["id"], title=show(phrase(f"did_{row['type']}", name=row["name"] or ""), lang), amount=row["amount"],
        balance_change=row["balance"], day=show_date(row["shop_day"], lang), is_undo=row["reverses"] is not None,
        undone=row["reversed_by"] is not None,
        was=show(was_phrase(*was), lang) if was[0] and was != now else None, voice=row["voice"],
    )


def daily_call(
    daily: Row, ring: datetime | None, past: list[Row], written: dict[UUID, list[UUID]], cards: dict[UUID, Card], lang: Lang
) -> s.DailyCall:
    def changes(call: UUID) -> list[s.ChangeOut]:
        lines = [v for draft in written[call] if draft in cards for v in cards[draft].lines]
        return [s.ChangeOut(title=show(v.title, lang), amount=v.amount) for v in lines]

    return s.DailyCall(
        mode=daily["call_mode"], time=daily["call_time"].strftime("%H:%M"),
        days=[s.DayOut(number=n, name=weekday(n, lang), on=n in daily["call_days"]) for n in range(7)],
        next=s.RingOut(at=ring.astimezone(INDIA), day=show_date(ring.astimezone(INDIA).date(), lang)) if ring else None,
        past=[
            s.CallOut(
                id=c["id"], at=c["started_at"], answered=c["answered"],
                day=show_date(c["started_at"].astimezone(INDIA).date(), lang),
                changes=changes(c["id"]),
            )
            for c in past
        ],
    )
