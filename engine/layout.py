"""Room placement: fill the buildable area with a two-storey family house.

One hand-designed arrangement (a "template") stretches to fit the plot. The
front and the middle are always the same. Seen from above, road at the bottom:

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

The style decides the rear rows:

    style               ground floor                     first floor
    typical             Family lounge | Bath | Bedroom   TV lounge | Dining
    bedrooms_upstairs   Family lounge                    Bedroom | Bath | Study

Terraced houses touch their neighbours, so no window is ever placed on a side
wall. Rooms in the middle get daylight from the air well, open to the sky.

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
FLOOR_HEIGHT, CEILING_HEIGHT, MUMTY_HEIGHT = 11, 10, 9
PLINTH = 2


class LayoutError(ValueError):
    """This house cannot be placed on this plot; the message says why."""


STYLES = ("typical", "bedrooms_upstairs")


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
    """

    bedrooms: int = 3
    style: str = "typical"
    spare_room: str = "Study"

    def __post_init__(self):
        if self.bedrooms not in (3, 4):
            raise LayoutError(f"This layout has 3 or 4 bedrooms, not {self.bedrooms!r}")
        if self.style not in STYLES:
            raise LayoutError(f"Unknown style {self.style!r}. Choose from: {', '.join(STYLES)}")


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

    def outer(self, kind: str, name: str, wall: str, width: float) -> None:
        """Put an opening in the middle of a room's 'front' or 'rear' outside wall."""
        x1, y1, x2, y2 = self.cells[name]
        self._add(kind, True, y1 if wall == "front" else y2, x1, x2, width, 0.5)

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

    left, front, right, rear = envelope.bounds
    min_depth = MIDDLE_DEPTH + 2 * MIN_BAND + WALL
    if right - left < MIN_WIDTH or rear - front < min_depth:
        raise LayoutError(
            f"The buildable area is {right - left:g} x {rear - front:g} ft. "
            f"This layout needs at least {MIN_WIDTH} x {min_depth:g} ft")
    width = _quarter(min(right - left, MAX_WIDTH))
    depth = _quarter(min(rear - front, MIDDLE_DEPTH + 2 * MAX_BAND + WALL))
    left += (right - left - width) / 2  # a wide plot keeps equal side gardens
    block = Rect(left, front, width, depth)

    # From here on, measure between the middles of the outer walls.
    left, front, width, depth = left + WALL / 2, front + WALL / 2, width - WALL, depth - WALL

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

    max_porch = category["max_porch_sq_ft"]
    porch_x = _quarter(min(11, max_porch / (front_line - WALL) + WALL))
    porch_min = rules["house_rules"]["porch"]["min_width_ft"] + WALL
    if porch_x < porch_min:
        raise LayoutError(f"A {max_porch:g} sq ft car porch is too small for this layout")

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

    porch = g.rooms[0].rect
    return Plan(plot_width, plot_depth, [g.build(), f.build(), m.build()], plinth=PLINTH,
                porch_area=porch.width * porch.depth)
