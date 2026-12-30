"""Small local-only guide for previewing Studio without a Qwen endpoint."""

import re
from collections import Counter

from buildgen_api.brief_contracts import StructuredBrief
from buildgen_api.design_chat import DesignReply


ROOMS = {
    "bedroom": r"(?:bed\s*rooms?|beds?)", "bath": r"(?:bath\s*rooms?|baths?|toilets?)",
    "living": r"(?:living(?:\s+(?:rooms?|areas?))?|lounges?)", "kitchen": r"kitchens?",
    "terrace": r"(?:terraces?|patios?|balcon(?:y|ies))",
}
LABELS = {"bedroom": ("bedroom", "bedrooms"), "bath": ("bathroom", "bathrooms"),
          "living": ("living room", "living rooms"), "kitchen": ("kitchen", "kitchens"), "terrace": ("patio", "patios")}
COUNTS = {word: number for number, word in enumerate(("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"))}
COUNTS.update({"a": 1, "an": 1, "another": 1})
NUMBER = "|".join(COUNTS)
UNIT = r"m(?:m|etres?|eters?)?|ft|feet|foot"


def dimension(value, unit):
    factor = 304.8 if unit in {"ft", "feet", "foot"} else 1 if unit == "mm" else 1000
    return round(float(value) * factor)


def room_summary(counts):
    names = [f"{count} {LABELS[kind][count != 1]}" for kind, count in counts.items() if count]
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]


async def guide(turn):
    latest = turn.messages[-1].content
    text = latest.lower()
    previous = turn.draft
    if re.search(r"\b(?:two|2|multi)[ -]?(?:storeys?|stories|floors?|level)|\bupstairs\b", text):
        return DesignReply(reply="This preview draws one floor at a time. Which rooms would you like on the first floor?", brief=None)

    counts = Counter(room.type for room in previous.rooms) if previous else Counter()
    updated = False
    for kind, pattern in ROOMS.items():
        match = re.search(rf"\b(?:(?P<count>\d+|{NUMBER})\s+)?{pattern}\b", text)
        if not match:
            continue
        segment = re.split(r"[,;.!?]|\band\b", text[:match.start()])[-1]
        removing = re.search(r"\b(?:no|without|skip|drop|remove|delete)\b", segment)
        if re.search(r"\b(?:next to|beside|near|adjacent to|connects? to)\b", segment) and kind in counts:
            continue
        amount = match["count"] or "1"
        count = int(amount) if amount.isdigit() else COUNTS[amount]
        if removing:
            counts[kind] = max(0, counts[kind] - count) if match["count"] else 0
        elif "another" == amount or re.search(r"\b(?:add|extra)\b", segment):
            counts[kind] += count
        else:
            counts[kind] = count if match["count"] else max(1, counts[kind])
        updated = True

    if not sum(counts.values()):
        return DesignReply(reply="Which rooms should I include? For example, two bedrooms, a bathroom, and an open kitchen and living room.", brief=None)
    if sum(counts.values()) > 20:
        return DesignReply(reply="Which rooms would you like to prioritize for a smaller first sketch?", brief=None)

    size = re.search(rf"\b(\d+(?:\.\d+)?)\s*({UNIT})?\s*(?:×|x|by)\s*(\d+(?:\.\d+)?)\s*({UNIT})?\b", text)
    area = sum(count * {"bedroom": 13, "bath": 6, "living": 23, "kitchen": 12, "terrace": 9}[kind]
               for kind, count in counts.items())
    width = previous.plotWidthMm if previous else max(7000, round((area * 1.55) ** .5) * 1000)
    depth = previous.plotDepthMm if previous else max(6000, round(width / 1250) * 1000)
    if size:
        first, first_unit, second, second_unit = size.groups()
        width = dimension(first, first_unit or second_unit or "m")
        depth = dimension(second, second_unit or first_unit or "m")
    if previous and re.search(r"\b(?:bigger|larger|more spacious|smaller|more compact)\b", text):
        scale = .85 if "smaller" in text or "compact" in text else 1.15
        width, depth = round(width * scale), round(depth * scale)
        updated = True
    if min(width, depth) < 1000 or max(width, depth) > 1_000_000:
        return DesignReply(reply="Could you double-check the overall width and depth? You can give them in feet or metres.", brief=None)

    rooms = [{"id": f"{kind}-{index}", "type": kind} for kind, count in counts.items() for index in range(1, count + 1)]
    summary = room_summary(counts)
    notes = " ".join(filter(None, (previous.text if previous else "", latest)))[-4000:]
    brief = StructuredBrief(schemaVersion=1, name=previous.name if previous else "My floor plan", text=notes,
                            plotWidthMm=width, plotDepthMm=depth, rooms=rooms, relationships=[])
    if not updated and not size:
        return DesignReply(reply=f"I have {summary} so far. Which room or overall size would you like to change?", brief=None)
    footprint = f"{width / 1000:g} × {depth / 1000:g} metres"
    reply = f"I’ve {'updated the plan to include' if previous else 'put together'} {summary}. "
    reply += f"I’ll use the size you gave me ({footprint})." if size else f"I’ll use {footprint} as the starting size."
    return DesignReply(reply=reply + " You can generate a draft or tell me what you’d like to change.", brief=brief)
