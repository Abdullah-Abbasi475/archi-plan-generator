"""Room placement: fill the buildable area with a two-storey family house.

There are three hand-designed arrangements ("templates") that stretch to fit the
plot. Seen from above, road at the bottom, this is the passage house:

    ground floor                      first floor
    +---------------------+           +-----------------------------+
    | rear row            |           | rear row                    |
    +---------------------+           +-----------------------------+
    | Passage             |           | Passage                     |
    +----+------+---------+           +----+------+------+--+-------+
    |Hall|Stairs|Well |Kit|           |Hall|Stairs| Well |Lob|Dres- |  middle
    |    |      |WC|St|chn|           |    |      |Ba|Ba  |by|sing  |
    +----+------+---------+           +----+------+--+--------------+
    | Porch | Drawing     |           | Bedroom      | Bedroom      |  front
    +-------+-------------+           +--------------+--------------+

Its front and middle are always the same. The style decides the rear rows:

    style               ground floor                     first floor
    typical             Family lounge | Bath | Bedroom   TV lounge | Dining
    bedrooms_upstairs   Family lounge                    Bedroom | Bath | Study

The style "lounge_hub" is the other template. It has no passage. The main door
opens into the TV lounge and everything else opens off it, on both floors:

    +---------+----+----+---------+
    |         |Bath|Bath|         |
    | Bedroom +----+----+ Bedroom |  rear
    |         |  Lobby  |         |
    +---------+---------+---------+
    |            |     Stairs     |
    |            +----------------+
    | TV lounge  |    Air well    |  middle
    |            +---------+------+
    |            | Kitchen | WC   |
    +---------+--+---------+------+
    | Porch   | Drawing and       |  front
    |         | dining            |
    +---------+-------------------+

The style "compact" is the third template, for narrow plots of about 5 marla:

    ground floor                      first floor
    +----+-----------+-------+        +----+-----------+--------+
    |Bath| Bedroom 1 |Kitchen|        |Bath| Bedroom 3 |Dressing|  rear
    +----+           |       |        +----+           +--------+
    |    |           |       |        |    |           |Pantry  |
    |Air +-------+---+-------+        |Air +-------+---+--------+
    |well|       | Lobby     |        |well|       | Lobby      |
    |    | TV    +-----------+        |    | TV    +------------+  middle
    +----+ lounge| Stairs    |        +----+ lounge| Stairs     |
    |WC  |       |           |        |Bath|       |            |
    +----+--+----+-----------+        +----+--+----+------------+
    | Porch | Drawing room   |        |Bedroom| Dining room     |  front
    +-------+----------------+        +-------+-----------------+

Terraced houses touch their neighbours, so no window is ever placed on a side
wall. Rooms in the middle get daylight from the air well, open to the sky, and the
hub and compact lounges also through a wide opening to the front room.

The code first cuts the house into cells along the middle of its walls, then
shrinks every cell by half a wall on each side to get the clear room.
"""

import math
from dataclasses import dataclass

from engine.geometry import buildable_envelope
from engine.plan import Floor, Opening, Plan, Rect, Room
from engine.rules import find_category, get_setbacks

# Design choices, in feet. These are ours, not legal limits; the checker does the law.
WALL = 0.75            # 9 inch brick
MIN_WIDTH, MAX_WIDTH = 29.75, 45   # of the whole house, outer walls included
MIDDLE_DEPTH = 17.5
MIN_BAND, MAX_BAND = 12.25, 16   # depth of the front and rear rows of rooms
STAIRS_WIDTH, STAIRS_DEPTH = 7.75, 13
BATH_DEPTH = 7         # bathrooms in front of the air well
REAR_BATH_WIDTH, REAR_BATH_DEPTH = 6.25, 8
HUB_KITCHEN_DEPTH, HUB_WELL_DEPTH, HUB_STAIRS_DEPTH = 7.75, 5.75, 7.75
HUB_STAIRS_LENGTH = 14   # also the width of the kitchen and air well block
HUB_MIN_FRONT, HUB_MAX_FRONT, HUB_REAR_EXTRA = 12, 15, 1
COMPACT_MIN_WIDTH, COMPACT_MAX_WIDTH = 25, 30
COMPACT_WELL_WIDTH, COMPACT_STAIRS_WIDTH = 5.75, 7.75   # the left and right columns
COMPACT_STAIRS_DEPTH, COMPACT_LOBBY_DEPTH = 12, 4
COMPACT_MIN_BAND = 10.75
COMPACT_TOILET_DEPTH, COMPACT_BATH_DEPTH, COMPACT_PANTRY_DEPTH = 6.75, 9, 5.5
FLOOR_HEIGHT, CEILING_HEIGHT, MUMTY_HEIGHT = 11, 10, 9
PLINTH = 2


class LayoutError(ValueError):
    """This house cannot be placed on this plot; the message says why."""


BEDROOM_CHOICES = {"typical": (3, 4), "bedrooms_upstairs": (3, 4), "lounge_hub": (4,), "compact": (3,)}
STYLES = tuple(BEDROOM_CHOICES)


@dataclass(frozen=True)
class RoomList:
    """What the family wants. Every house also gets a drawing room, family
    lounge, kitchen, guest toilet, store, stairs and car porch.

    "typical" puts one bedroom downstairs, and a TV lounge and a dining room
    upstairs. A fourth bedroom goes upstairs too; then the TV lounge and the
    dining room share one room.

    "bedrooms_upstairs" keeps every bedroom upstairs. With 3 bedrooms,
    spare_room names the extra room there. With 4, that room is the fourth
    bedroom and shares a bathroom with bedroom 3.

    "lounge_hub" has a TV lounge in the middle of each floor and 2 bedrooms
    with bathrooms beside each one, so always 4.

    "compact" is for narrow plots of about 5 marla: one bedroom downstairs,
    two upstairs with a TV lounge and a dining room, so always 3. It has a
    pantry upstairs instead of a store.
    """

    bedrooms: int = 3
    style: str = "typical"
    spare_room: str = "Study"

    def __post_init__(self):
        if self.style not in STYLES:
            raise LayoutError(f"Unknown style {self.style!r}. Choose from: {', '.join(STYLES)}")
        choices = BEDROOM_CHOICES[self.style]
        if self.bedrooms not in choices:
            raise LayoutError(f"The {self.style} style has {' or '.join(map(str, choices))} bedrooms, "
                              f"not {self.bedrooms!r}")


class _FloorBuilder:
    """Collects cells and openings for one floor. (ox, oy) is where the cells start on the plot."""

    def __init__(self, level: str, outline: Rect, height: float, ceiling: float, ox: float, oy: float):
        self.level, self.outline, self.height, self.ceiling = level, outline, height, ceiling
        self.ox, self.oy = ox, oy
        self.cells: dict[str, tuple[float, float, float, float]] = {}
        self.rooms: list[Room] = []
        self.openings: list[Opening] = []

    def room(self, name: str, kind: str, x1: float, y1: float, x2: float, y2: float) -> None:
        self.cells[name] = (x1, y1, x2, y2)
        clear = Rect(self.ox + x1 + WALL / 2, self.oy + y1 + WALL / 2, x2 - x1 - WALL, y2 - y1 - WALL)
        self.rooms.append(Room(name, kind, clear, self.ceiling))

    def join(self, kind: str, a: str, b: str, width: float | None = None, at: float = 0.5) -> None:
        """Put an opening in the wall shared by a and b.

        width None means the whole shared wall. at slides the opening along
        it: 0 is the left or front end, 1 the right or rear end.
        """
        ax1, ay1, ax2, ay2 = self.cells[a]
        bx1, by1, bx2, by2 = self.cells[b]
        if ay2 == by1 or by2 == ay1:
            self._add(kind, True, ay2 if ay2 == by1 else ay1, max(ax1, bx1), min(ax2, bx2), width, at)
        elif ax2 == bx1 or bx2 == ax1:
            self._add(kind, False, ax2 if ax2 == bx1 else ax1, max(ay1, by1), min(ay2, by2), width, at)
        else:
            raise LayoutError(f"{a} and {b} do not share a wall")

    def outer(self, kind: str, name: str, wall: str, width: float, at: float = 0.5) -> None:
        """Put an opening in a room's 'front' or 'rear' outside wall; at works as in join."""
        x1, y1, x2, y2 = self.cells[name]
        self._add(kind, True, y1 if wall == "front" else y2, x1, x2, width, at)

    def _add(self, kind, horizontal, line, start, end, width, at) -> None:
        start, end = start + WALL / 2, end - WALL / 2  # keep clear of the corners
        width = end - start if width is None else width
        if width <= 0 or width > end - start + 1e-9:
            raise LayoutError(f"No space for a {width:g} ft {kind} on the {self.level} floor")
        s = start + at * (end - start - width)
        e = s + width
        points = (s, line, e, line) if horizontal else (line, s, line, e)
        x1, y1, x2, y2 = points
        self.openings.append(Opening(kind, self.ox + x1, self.oy + y1, self.ox + x2, self.oy + y2))

    def build(self) -> Floor:
        return Floor(self.level, self.outline, self.height, self.rooms, self.openings)


def _rear_row(floor: _FloorBuilder, left: str, right: str, right_width: float, bath: str,
              bath_users: list[str], front: float, width: float, depth: float) -> None:
    """Fill the rear row with a room, a bathroom and another room.

    The bathroom opens to every room in bath_users. The first of them also
    gets the dressing room in front of the bathroom, if there is space.
    """
    right_x = width - right_width
    bath_x = right_x - REAR_BATH_WIDTH
    floor.room(left, "habitable", 0, front, bath_x, depth)
    floor.room(right, "habitable", right_x, front, width, depth)
    bath_front = depth - REAR_BATH_DEPTH
    if bath_front - front >= 4:
        dressing = bath.replace("Bathroom", "Dressing")
        floor.room(dressing, "other", bath_x, front, right_x, bath_front)
        floor.join("door", bath_users[0], dressing, 2.5)
    else:
        bath_front = front
    floor.room(bath, "bathroom", bath_x, bath_front, right_x, depth)
    for room in bath_users:
        floor.join("door", room, bath, 2.5, at=0.2)
    floor.join("door", "Passage", left, 3)
    floor.join("door", "Passage", right, 3)
    floor.outer("window", left, "rear", 6)
    floor.outer("window", bath, "rear", 2)
    floor.outer("window", right, "rear", 5)


def _quarter(value: float) -> float:
    """Round down to 3 inches, so the sizes can be built."""
    return math.floor(value * 4 + 1e-9) / 4


def generate_house(plot_width: float, plot_depth: float, rules: dict, house_type: str | None = None,
                   side_1: str = "left", wanted: RoomList = RoomList()) -> Plan:
    """Return a two-storey house for this plot, or raise LayoutError.

    Run engine.checker.check_plan on the result: this function aims to follow
    the rules, the checker proves it.
    """
    category = find_category(rules, plot_width, plot_depth, house_type)
    envelope = buildable_envelope(plot_width, plot_depth, get_setbacks(category, side_1))
    if envelope is None:
        raise LayoutError("The setbacks leave nothing to build on")
    if category["max_storeys"] < 2:
        raise LayoutError("This layout needs two storeys and the rules allow only one")

    min_width, max_width = MIN_WIDTH, MAX_WIDTH
    if wanted.style == "compact":
        build = _compact_house
        min_width, max_width = COMPACT_MIN_WIDTH, COMPACT_MAX_WIDTH
        fixed = COMPACT_STAIRS_DEPTH + COMPACT_LOBBY_DEPTH + WALL
        min_depth, max_depth = fixed + 2 * COMPACT_MIN_BAND, fixed + 2 * MAX_BAND
    elif wanted.style == "lounge_hub":
        build = _hub_house
        fixed = HUB_KITCHEN_DEPTH + HUB_WELL_DEPTH + HUB_STAIRS_DEPTH + HUB_REAR_EXTRA + WALL
        min_depth, max_depth = fixed + 2 * HUB_MIN_FRONT, fixed + 2 * HUB_MAX_FRONT
    else:
        build = _passage_house
        min_depth, max_depth = (MIDDLE_DEPTH + 2 * band + WALL for band in (MIN_BAND, MAX_BAND))
    left, front, right, rear = envelope.bounds
    if right - left < min_width or rear - front < min_depth:
        raise LayoutError(
            f"The buildable area is {right - left:g} x {rear - front:g} ft. "
            f"This layout needs at least {min_width} x {min_depth:g} ft")
    if wanted.style == "compact" and right - left > max_width:
        raise LayoutError(f"The buildable area is {right - left:g} ft wide. "
                          f"This layout is for narrow houses, at most {max_width} ft wide")
    width = _quarter(min(right - left, max_width))
    depth = _quarter(min(rear - front, max_depth))
    left += (right - left - width) / 2  # a wide plot keeps equal side gardens
    block = Rect(left, front, width, depth)

    floors = build(block, category, rules, wanted)
    porch = next(r.rect for r in floors[0].rooms if r.kind == "porch")
    return Plan(plot_width, plot_depth, floors, plinth=PLINTH, porch_area=porch.width * porch.depth)


def _inside_walls(block: Rect) -> tuple[float, float, float, float]:
    """Corner and size of the block, measured between the middles of its outer walls."""
    return block.x + WALL / 2, block.y + WALL / 2, block.width - WALL, block.depth - WALL


def _porch_width(front_line: float, category: dict, rules: dict) -> float:
    max_porch = category["max_porch_sq_ft"]
    width = _quarter(min(11, max_porch / (front_line - WALL) + WALL))
    if width < rules["house_rules"]["porch"]["min_width_ft"] + WALL:
        raise LayoutError(f"A {max_porch:g} sq ft car porch is too small for this layout")
    return width


def _hub_house(block: Rect, category: dict, rules: dict, wanted: RoomList) -> list[Floor]:
    left, front, width, depth = _inside_walls(block)
    middle = HUB_KITCHEN_DEPTH + HUB_WELL_DEPTH + HUB_STAIRS_DEPTH
    front_line = _quarter((depth - middle - HUB_REAR_EXTRA) / 2)
    well_line = front_line + HUB_KITCHEN_DEPTH
    stairs_line = well_line + HUB_WELL_DEPTH
    rear_line = stairs_line + HUB_STAIRS_DEPTH
    lounge_x = width - HUB_STAIRS_LENGTH
    toilet_x = width - 4.75
    # Leave a wide gap between the lounge and the front room, for daylight.
    porch_min = rules["house_rules"]["porch"]["min_width_ft"] + WALL
    porch_x = min(_porch_width(front_line, category, rules), max(porch_min, lounge_x - 7))
    bath_width = _quarter(min(max(4.25, width * 0.145), 6))
    bath_x = _quarter(width / 2 - bath_width)
    middle_x, bath_end = bath_x + bath_width, bath_x + 2 * bath_width
    bath_front = depth - REAR_BATH_DEPTH

    floors = []
    for level, first_bed in (("ground", 1), ("first", 3)):
        ground = level == "ground"
        f = _FloorBuilder(level, block, FLOOR_HEIGHT, CEILING_HEIGHT, left, front)
        guests = "Drawing and dining" if ground else "Dining room"
        toilet = "Guest toilet" if ground else "Spare toilet"
        # A second real kitchen could count as a second home, so upstairs gets a pantry.
        kitchen = "Kitchen" if ground else "Pantry"
        corner = "Car porch" if ground else "Sitting area"
        beds = [f"Bedroom {first_bed}", f"Bedroom {first_bed + 1}"]
        baths = [f"Bathroom {first_bed}", f"Bathroom {first_bed + 1}"]

        f.room(corner, "porch" if ground else "habitable", 0, 0, porch_x, front_line)
        f.room(guests, "habitable", porch_x, 0, width, front_line)
        f.room("TV lounge", "habitable", 0, front_line, lounge_x, rear_line)
        f.room(kitchen, "kitchen" if ground else "other", lounge_x, front_line, toilet_x, well_line)
        f.room(toilet, "bathroom", toilet_x, front_line, width, well_line)
        f.room("Air well", "air_well", lounge_x, well_line, width, stairs_line)
        f.room("Stairs", "stairs", lounge_x, stairs_line, width, rear_line)
        f.room("Lobby", "other", bath_x, rear_line, bath_end, bath_front)
        f.room(beds[0], "habitable", 0, rear_line, bath_x, depth)
        f.room(beds[1], "habitable", bath_end, rear_line, width, depth)
        f.room(baths[0], "bathroom", bath_x, bath_front, middle_x, depth)
        f.room(baths[1], "bathroom", middle_x, bath_front, bath_end, depth)

        if ground:
            f.join("door", corner, "TV lounge", 3.5)  # the main door
            f.join("door", corner, guests, 3.5)  # guests need not cross the lounge
            if category["house_type"] == "detached":  # its porch must be open on two sides
                f._add("open", False, 0, 0, front_line, None, 0.5)
        else:
            f.join("open", corner, "TV lounge")
            f.outer("window", corner, "front", 6)
        f.outer("window", guests, "front", 8)
        f.join("open", guests, "TV lounge")
        f.join("door", guests, kitchen, 3)
        f.join("door", guests, toilet, 2.5)
        f.join("door", "TV lounge", kitchen, 3)
        f.join("open", "TV lounge", "Stairs")
        f.join("open", "TV lounge", "Lobby")
        f.join("window", "TV lounge", "Air well", 4)
        f.join("window", kitchen, "Air well", 3)
        f.join("window", toilet, "Air well", 2)
        for bed, bath in zip(beds, baths):
            f.join("door", "Lobby", bed, 3)
            f.join("door", bed, bath, 2.5)
            f.outer("window", bed, "rear", 5)
            f.outer("window", bath, "rear", 2)
        floors.append(f.build())

    # Mumty: only the stairs, with a door at the top onto the roof.
    tower = Rect(left + lounge_x - WALL / 2, front + stairs_line - WALL / 2,
                 HUB_STAIRS_LENGTH + WALL, HUB_STAIRS_DEPTH + WALL)
    m = _FloorBuilder("mumty", tower, MUMTY_HEIGHT, MUMTY_HEIGHT - 1, left, front)
    m.room("Stairs", "stairs", lounge_x, stairs_line, width, rear_line)
    m._add("door", False, lounge_x, stairs_line, rear_line, 3, 0)
    return floors + [m.build()]


def _compact_house(block: Rect, category: dict, rules: dict, wanted: RoomList) -> list[Floor]:
    left, front, width, depth = _inside_walls(block)
    middle = COMPACT_STAIRS_DEPTH + COMPACT_LOBBY_DEPTH
    # The narrowest legal porch, so its area limit decides how deep the front row may be.
    porch_width = rules["house_rules"]["porch"]["min_width_ft"]
    porch_x = porch_width + WALL
    front_line = _quarter(min((depth - middle) / 2, category["max_porch_sq_ft"] / porch_width + WALL))
    depth = min(depth, front_line + middle + MAX_BAND)
    block = Rect(block.x, block.y, block.width, depth + WALL)
    stairs_end = front_line + COMPACT_STAIRS_DEPTH
    rear_line = front_line + middle

    well_x = COMPACT_WELL_WIDTH
    stairs_x = width - COMPACT_STAIRS_WIDTH
    kitchen_x = width - _quarter(max(6.25, width * 0.27))
    toilet_line = front_line + COMPACT_TOILET_DEPTH
    bath_front = depth - COMPACT_BATH_DEPTH
    # Upstairs the dining room must keep a wide gap to the lounge, for daylight.
    dining_x = min(_quarter(width / 2), stairs_x - WALL - 4)

    floors = []
    for level in ("ground", "first"):
        ground = level == "ground"
        f = _FloorBuilder(level, block, FLOOR_HEIGHT, CEILING_HEIGHT, left, front)
        guests = "Drawing room" if ground else "Dining room"
        front_left = "Car porch" if ground else "Bedroom 2"
        front_split = porch_x if ground else dining_x
        toilet = "Guest toilet" if ground else "Bathroom 2"
        bed, bath = ("Bedroom 1", "Bathroom 1") if ground else ("Bedroom 3", "Bathroom 3")

        f.room(front_left, "porch" if ground else "habitable", 0, 0, front_split, front_line)
        f.room(guests, "habitable", front_split, 0, width, front_line)
        f.room(toilet, "bathroom", 0, front_line, well_x, toilet_line)
        f.room("Air well", "air_well", 0, toilet_line, well_x, bath_front)
        f.room(bath, "bathroom", 0, bath_front, well_x, depth)
        f.room("TV lounge", "habitable", well_x, front_line, stairs_x, rear_line)
        f.room("Stairs", "stairs", stairs_x, front_line, width, stairs_end)
        f.room("Lobby", "other", stairs_x, stairs_end, width, rear_line)
        f.room(bed, "habitable", well_x, rear_line, kitchen_x, depth)

        f.join("door", front_left, "TV lounge", 3)  # downstairs this is the main door
        f.join("open", guests, "TV lounge")
        f.join("open", "TV lounge", "Lobby")
        f.join("open", "Stairs", "Lobby")
        f.join("door", "TV lounge", bed, 3, at=0)
        f.join("door", bed, bath, 2.5)
        f.join("window", "TV lounge", "Air well", 5)
        f.join("window", toilet, "Air well", 2)
        f.outer("window", guests, "front", 6)
        f.outer("window", bed, "rear", 6)
        f.outer("window", bath, "rear", 2)
        if ground:
            f.join("door", "TV lounge", toilet, 2.5)
            f.room("Kitchen", "kitchen", kitchen_x, rear_line, width, depth)
            f.join("door", "Lobby", "Kitchen", 3)
            f.outer("window", "Kitchen", "rear", 2.5, at=0)
            f.outer("door", "Kitchen", "rear", 2.5, at=1)  # the way to the rear open space
        else:
            pantry_line = rear_line + COMPACT_PANTRY_DEPTH
            f.join("door", front_left, toilet, 2.5)
            f.outer("window", front_left, "front", 6)
            f.room("Pantry", "other", kitchen_x, rear_line, width, pantry_line)
            f.room("Dressing", "other", kitchen_x, pantry_line, width, depth)
            f.join("door", "Lobby", "Pantry", 2.5)
            f.join("door", bed, "Dressing", 2.5)
            f.outer("window", "Dressing", "rear", 3)
        floors.append(f.build())

    # Mumty: the stairs, and the lobby as a landing that opens onto the roof.
    tower = Rect(left + stairs_x - WALL / 2, front + front_line - WALL / 2,
                 COMPACT_STAIRS_WIDTH + WALL, middle + WALL)
    m = _FloorBuilder("mumty", tower, MUMTY_HEIGHT, MUMTY_HEIGHT - 1, left, front)
    m.room("Stairs", "stairs", stairs_x, front_line, width, stairs_end)
    m.room("Roof landing", "other", stairs_x, stairs_end, width, rear_line)
    m.join("open", "Stairs", "Roof landing")
    m.outer("door", "Roof landing", "rear", 3)
    return floors + [m.build()]


def _passage_house(block: Rect, category: dict, rules: dict, wanted: RoomList) -> list[Floor]:
    left, front, width, depth = _inside_walls(block)

    # Lines that cut the house from front to rear...
    front_line = _quarter((depth - MIDDLE_DEPTH) / 2)
    well_line = front_line + BATH_DEPTH
    passage_line = front_line + STAIRS_DEPTH
    rear_line = front_line + MIDDLE_DEPTH
    # ...and from left to right.
    stairs_x = _quarter(min(max(4, width * 0.13), 5))
    wet_x = stairs_x + STAIRS_WIDTH
    wet_width = _quarter(min(max(11, width * 0.33), 15))
    split_x = wet_x + _quarter(wet_width / 2)
    kitchen_x = wet_x + wet_width

    porch_x = _porch_width(front_line, category, rules)

    typical = wanted.style == "typical"
    # Upstairs dining leaves the front room to the guests.
    drawing = "Drawing room" if typical else "Drawing and dining"
    side_room = _quarter(max(9.5, width * 0.32))      # a small room beside the rear bathroom
    big_side_room = _quarter((width - REAR_BATH_WIDTH) * 0.46)

    # Ground floor
    g = _FloorBuilder("ground", block, FLOOR_HEIGHT, CEILING_HEIGHT, left, front)
    g.room("Car porch", "porch", 0, 0, porch_x, front_line)
    g.room(drawing, "habitable", porch_x, 0, width, front_line)
    g.room("Hall", "other", 0, front_line, stairs_x, passage_line)
    g.room("Stairs", "stairs", stairs_x, front_line, wet_x, passage_line)
    g.room("Guest toilet", "bathroom", wet_x, front_line, split_x, well_line)
    g.room("Store", "other", split_x, front_line, kitchen_x, well_line)
    g.room("Air well", "air_well", wet_x, well_line, kitchen_x, passage_line)
    g.room("Kitchen", "kitchen", kitchen_x, front_line, width, passage_line)
    g.room("Passage", "other", 0, passage_line, width, rear_line)
    if category["house_type"] == "detached":  # its porch must be open on two sides
        g._add("open", False, 0, 0, front_line, None, 0.5)
    g.join("door", "Car porch", "Hall", 3)
    g.join("door", "Car porch", drawing, 3.5, at=0.8)
    g.join("open", "Hall", "Passage")
    g.join("open", "Stairs", "Passage")
    g.join("door", drawing, "Guest toilet", 2.5)
    g.join("door", drawing, "Kitchen", 3)
    g.join("door", "Store", "Kitchen", 2.5)
    g.join("door", "Kitchen", "Passage", 3)
    g.join("window", "Guest toilet", "Air well", 2)
    g.join("window", "Kitchen", "Air well", 3)
    g.outer("window", drawing, "front", 8)
    if typical:
        _rear_row(g, "Family lounge", "Bedroom 1", big_side_room, "Bathroom 1", ["Bedroom 1"],
                  rear_line, width, depth)
    else:
        g.room("Family lounge", "habitable", 0, rear_line, width, depth)
        g.join("door", "Passage", "Family lounge", 5)
        g.outer("window", "Family lounge", "rear", 12)

    # First floor: the stairs and the air well stay exactly above the ones below.
    f = _FloorBuilder("first", block, FLOOR_HEIGHT, CEILING_HEIGHT, left, front)
    first_number = 2 if typical else 1
    bed_a, bed_b = f"Bedroom {first_number}", f"Bedroom {first_number + 1}"
    bath_a, bath_b = f"Bathroom {first_number}", f"Bathroom {first_number + 1}"
    dressing_b = f"Dressing {first_number + 1}"
    f.room(bed_a, "habitable", 0, 0, split_x, front_line)
    f.room(bed_b, "habitable", split_x, 0, width, front_line)
    f.room("Hall", "other", 0, front_line, stairs_x, passage_line)
    f.room("Stairs", "stairs", stairs_x, front_line, wet_x, passage_line)
    f.room(bath_a, "bathroom", wet_x, front_line, split_x, well_line)
    f.room(bath_b, "bathroom", split_x, front_line, kitchen_x, well_line)
    f.room("Air well", "air_well", wet_x, well_line, kitchen_x, passage_line)
    f.room("Passage", "other", 0, passage_line, width, rear_line)
    lobby_x = kitchen_x + 4.5
    if width - lobby_x >= 5:
        f.room(dressing_b, "other", lobby_x, front_line, width, passage_line)
        f.join("door", bed_b, dressing_b, 2.5)
    else:
        lobby_x = width
    f.room("Lobby", "other", kitchen_x, front_line, lobby_x, passage_line)
    f.join("door", "Hall", bed_a, 3)
    f.join("open", "Hall", "Passage")
    f.join("open", "Stairs", "Passage")
    f.join("open", "Lobby", "Passage")
    f.join("door", "Lobby", bed_b, 3)
    for bed, bath in ((bed_a, bath_a), (bed_b, bath_b)):
        f.join("door", bed, bath, 2.5)
        f.join("window", bath, "Air well", 2)
        f.outer("window", bed, "front", 6)

    if typical and wanted.bedrooms == 4:
        _rear_row(f, "TV lounge and dining", "Bedroom 4", big_side_room, "Bathroom 4", ["Bedroom 4"],
                  rear_line, width, depth)
    elif typical:
        dining_x = _quarter(width * 0.55)
        f.room("TV lounge", "habitable", 0, rear_line, dining_x, depth)
        f.room("Dining room", "habitable", dining_x, rear_line, width, depth)
        f.join("door", "Passage", "TV lounge", 5)
        f.join("door", "Passage", "Dining room", 3)
        f.join("open", "TV lounge", "Dining room", 6)
        f.outer("window", "TV lounge", "rear", 6)
        f.outer("window", "Dining room", "rear", 6)
    else:
        right = "Bedroom 4" if wanted.bedrooms == 4 else wanted.spare_room
        users = ["Bedroom 3", "Bedroom 4"] if wanted.bedrooms == 4 else ["Bedroom 3"]
        _rear_row(f, "Bedroom 3", right, side_room, "Bathroom 3", users, rear_line, width, depth)

    # Mumty: only the stairs and a landing that opens onto the roof.
    tower = Rect(left + stairs_x - WALL / 2, front + front_line - WALL / 2,
                 STAIRS_WIDTH + WALL, MIDDLE_DEPTH + WALL)
    m = _FloorBuilder("mumty", tower, MUMTY_HEIGHT, MUMTY_HEIGHT - 1, left, front)
    m.room("Stairs", "stairs", stairs_x, front_line, wet_x, passage_line)
    m.room("Roof landing", "other", stairs_x, passage_line, wet_x, rear_line)
    m.join("open", "Stairs", "Roof landing")
    m.outer("door", "Roof landing", "rear", 3)

    return [g.build(), f.build(), m.build()]
