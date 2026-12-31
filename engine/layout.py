"""Room placement: fill the buildable area with a two-storey family house.

There are four hand-designed arrangements ("templates") that stretch to fit the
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
    +-------+-----------+----+        +--------+-----------+----+
    |Kitchen| Bedroom 1 |Bath|        |Washroom| Bedroom 3 |Bath|  rear
    |       |           +----+        +--------+           +----+
    |       |           |    |        |Wash    |           |    |
    +-------+---+-------+Air |        +--------+--+--------+Air |
    | Lobby     | TV    |well|        | Lobby     | Dining |well|
    +-----------+ lounge|    |        +-----------+ room   |    |  middle
    | Stairs    |       +----+        | Stairs    |        +----+
    |           |       |WC  |        |           |        |Bath|
    |           +--+----+----+        |           |        |    |
    |           |In| Drawing |        |           |        |    |
    +-----------+--+ and     |        +-----------+-+------+----+
    | Car porch    | dining  |        | TV lounge   | Bedroom 2 |  front
    +--------------+---------+        +-------------+-----------+

"In" is the entrance: guests turn right into their own room, family goes ahead.
Its stair tower also holds a room and a washroom on the roof, if the rules
allow one that big.

The stairs of the compact house can also start beside the main door. That is the
fourth template, for two families or for a family that may rent out a floor later:

    ground floor                      first floor
    +----------+----+-------+         +----------+----+-------+
    |          |Bath|       |         |          |Bath|Pantry |
    | Bedroom 1+----+Kitchen|         | Bedroom 3+----+or     |  rear
    |          |Lob.|       |         |          |Lob.|kitchen|
    +-------+--+----+--+----+         +-------+--+----+--+----+
    | Stairs|          |Air |         | Stairs|          |Air |
    |       | TV lounge|well|         |       | Dining   |well|  middle
    +-------+          +----+         +-------+ room     +----+
    | Hall  |          |WC  |         |Landing|          |Bath|
    +-------+---+------+----+         +-------+--+-------+----+
    | Car porch | Drawing   |         | TV lounge| Bedroom 2  |  front
    |           | and dining|         |          |            |
    +-----------+-----------+         +----------+------------+

With stairs "by_door" everyone enters the hall, and the family goes on into the
lounge through a gap that a partition can close. With "own_door" the hall is only
for the stairs, and the lounge has its own door from the porch. For two homes the
gap is closed, and the pantry upstairs becomes a real kitchen.

The typical passage house does the same for two homes: the passage gets a door
just past the stairs, and a kitchen goes upstairs.

Terraced houses touch their neighbours, so no window is ever placed on a side
wall. Rooms in the middle get daylight from the air well, open to the sky, and the
hub lounge and the middle rooms of the compact house also through a wide opening to the front room.

The code first cuts the house into cells along the middle of its walls, then
shrinks every cell by half a wall on each side to get the clear room.
"""

import math
from dataclasses import dataclass

from engine.geometry import buildable_envelope
from engine.plan import Floor, Opening, Plan, Rect, Room
from engine.room_sizes import Change, change_sizes
from engine.room_uses import LayoutError, change_uses
from engine.rules import find_category, get_setbacks, mumty_max_area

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
TWO_HOMES_MIN_WIDTH = 33.5   # for the typical style, to fit a kitchen upstairs
COMPACT_MIN_WIDTH, COMPACT_MAX_WIDTH = 25, 30
FRONT_STAIRS_MAX_WIDTH = 33.5
COMPACT_STAIRS_WIDTH, COMPACT_WELL_WIDTH = 7.25, 5.75   # the left and right columns
COMPACT_STAIRS_DEPTH, COMPACT_LOBBY_DEPTH = 11.75, 4
COMPACT_MIN_BAND = 10.5
COMPACT_GUEST_EXTRA = 4   # how much deeper the guest room is than the porch
COMPACT_TOILET_DEPTH, COMPACT_WELL_DEPTH, COMPACT_WASH_DEPTH = 5.75, 10.75, 5
COMPACT_MAX_BATH_DEPTH = 9
COMPACT_KITCHEN_LOBBY_DEPTH = 4   # with the stairs at the front
ROOF_TOWER_WIDTH = 12.5   # outer walls included, when it holds a room
ROOF_WASHROOM_DEPTH, ROOF_ROOM_DEPTH = 7.25, 10
FLOOR_HEIGHT, CEILING_HEIGHT, MUMTY_HEIGHT = 11, 10, 9
PLINTH = 2


BEDROOM_CHOICES = {"typical": (3, 4), "bedrooms_upstairs": (3, 4), "lounge_hub": (4,), "compact": (3,)}
STYLES = tuple(BEDROOM_CHOICES)
# How the stairs can be entered, by style and number of homes. The first is used if nobody chooses.
STAIRS_CHOICES = {
    ("typical", 1): ("inside",), ("bedrooms_upstairs", 1): ("inside",), ("lounge_hub", 1): ("inside",),
    ("compact", 1): ("inside", "by_door", "own_door"),
    ("typical", 2): ("by_door",), ("compact", 2): ("own_door", "by_door"),
}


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
    two upstairs, so always 3. Guests sit and eat in one room downstairs with
    its own washroom. Upstairs has a TV lounge, and a dining room with a
    washroom. The roof has a room with a washroom if the rules leave space,
    unless roof_room is False.

    homes is 2 when a family lives on each floor; each then has its own kitchen
    and front door. Many plots may hold only one home: check_plan tells.

    stairs is "inside", "by_door" (beside the main door, so a partition can
    split the house later) or "own_door" (their own door from the car porch).
    None takes the usual one from STAIRS_CHOICES.

    uses renames rooms: (level, name now, new use), as engine.room_uses allows.

    sizes moves inside walls, in order: (level, room, side, feet outward), as
    engine.room_sizes allows. It uses the names from before any change of use.
    """

    bedrooms: int = 3
    style: str = "typical"
    spare_room: str = "Study"
    homes: int = 1
    stairs: str | None = None
    roof_room: bool = True
    uses: tuple[tuple[str, str, str], ...] = ()
    sizes: tuple[Change, ...] = ()

    def __post_init__(self):
        if self.style not in STYLES:
            raise LayoutError(f"Unknown style {self.style!r}. Choose from: {', '.join(STYLES)}")
        choices = BEDROOM_CHOICES[self.style]
        if self.bedrooms not in choices:
            raise LayoutError(f"The {self.style} style has {' or '.join(map(str, choices))} bedrooms, "
                              f"not {self.bedrooms!r}")
        if (self.style, self.homes) not in STAIRS_CHOICES:
            raise LayoutError(f"The {self.style} style cannot be split into {self.homes!r} homes")
        if self.stairs not in (None, *STAIRS_CHOICES[self.style, self.homes]):
            raise LayoutError(f"The {self.style} style for {self.homes} home(s) has stairs "
                              f"{' or '.join(STAIRS_CHOICES[self.style, self.homes])}, not {self.stairs!r}")

    @property
    def stairs_entry(self) -> str:
        return self.stairs or STAIRS_CHOICES[self.style, self.homes][0]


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
        at_front = wanted.stairs_entry != "inside"
        build = _compact_house_front_stairs if at_front else _compact_house
        min_width, max_width = COMPACT_MIN_WIDTH, FRONT_STAIRS_MAX_WIDTH if at_front else COMPACT_MAX_WIDTH
        fixed = COMPACT_STAIRS_DEPTH + COMPACT_LOBBY_DEPTH + WALL
        min_depth, max_depth = fixed + 2 * COMPACT_MIN_BAND, fixed + 2 * MAX_BAND
    elif wanted.style == "lounge_hub":
        build = _hub_house
        fixed = HUB_KITCHEN_DEPTH + HUB_WELL_DEPTH + HUB_STAIRS_DEPTH + HUB_REAR_EXTRA + WALL
        min_depth, max_depth = fixed + 2 * HUB_MIN_FRONT, fixed + 2 * HUB_MAX_FRONT
    else:
        build = _passage_house
        min_width = TWO_HOMES_MIN_WIDTH if wanted.homes == 2 else MIN_WIDTH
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
    plan = Plan(plot_width, plot_depth, floors, plinth=PLINTH, units=wanted.homes,
                porch_area=porch.width * porch.depth)
    plan = change_sizes(plan, wanted.sizes, rules, house_type, side_1)
    return change_uses(plan, wanted.uses)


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
    lounge_x = COMPACT_STAIRS_WIDTH
    well_x = width - COMPACT_WELL_WIDTH
    # The porch reaches past the stairs, just enough for a 3 ft main door into the lounge.
    # Its area limit then decides how deep the front row may be.
    porch_x = lounge_x + 3 + WALL
    front_line = _quarter(min((depth - middle) / 2, category["max_porch_sq_ft"] / (porch_x - WALL) + WALL))
    depth = min(depth, front_line + middle + MAX_BAND)
    stairs_end = front_line + COMPACT_STAIRS_DEPTH
    rear_line = front_line + middle
    kitchen_x = _quarter(max(6.25, width * 0.25))
    guest_line = front_line + COMPACT_GUEST_EXTRA
    toilet_line = guest_line + COMPACT_TOILET_DEPTH
    bath_front = depth - min(COMPACT_MAX_BATH_DEPTH, depth - toilet_line - COMPACT_WELL_DEPTH)
    # Upstairs the front lounge keeps a wide gap to the dining room, for daylight.
    front_lounge_x = max(_quarter(width / 2), lounge_x + 4 + WALL)

    floors = []
    outline = Rect(block.x, block.y, block.width, depth + WALL)
    for level in ("ground", "first"):
        ground = level == "ground"
        f = _FloorBuilder(level, outline, FLOOR_HEIGHT, CEILING_HEIGHT, left, front)
        front_left, front_right = ("Car porch", "Drawing and dining") if ground else ("TV lounge", "Bedroom 2")
        front_split = porch_x if ground else front_lounge_x
        row_line = guest_line if ground else front_line  # where the middle room and washroom start
        middle_room = "TV lounge" if ground else "Dining room"
        toilet = "Guest toilet" if ground else "Bathroom 2"
        bed, bath = ("Bedroom 1", "Bathroom 1") if ground else ("Bedroom 3", "Bathroom 3")

        f.room(front_left, "porch" if ground else "habitable", 0, 0, front_split, front_line)
        f.room(front_right, "habitable", front_split, 0, width, row_line)
        f.room("Stairs", "stairs", 0, front_line, lounge_x, stairs_end)
        f.room("Lobby", "other", 0, stairs_end, lounge_x, rear_line)
        f.room(middle_room, "habitable", lounge_x, row_line, well_x, rear_line)
        f.room(toilet, "bathroom", well_x, row_line, width, toilet_line)
        f.room("Air well", "air_well", well_x, toilet_line, width, bath_front)
        f.room(bath, "bathroom", well_x, bath_front, width, depth)
        f.room(bed, "habitable", kitchen_x, rear_line, well_x, depth)

        f.join("open", middle_room, "Lobby")
        f.join("open", "Stairs", "Lobby")
        f.join("door", middle_room, bed, 3, at=1)
        f.join("door", bed, bath, 2.5)
        f.join("door", front_right, toilet, 2.5)
        f.join("window", middle_room, "Air well", 5)
        f.join("window", toilet, "Air well", 2)
        f.outer("window", front_right, "front", 6)
        f.outer("window", bed, "rear", 6)
        f.outer("window", bath, "rear", 2)
        if ground:
            f.room("Entrance", "other", lounge_x, front_line, porch_x, guest_line)
            f.join("door", front_left, "Entrance", 3)  # the main door
            f.join("open", "Entrance", "TV lounge")
            f.join("door", "Entrance", front_right, 3)
            f.join("open", front_right, "TV lounge", 5)
            f.join("door", "TV lounge", toilet, 2.5)  # so the family need not cross the drawing room
            f.room("Kitchen", "kitchen", 0, rear_line, kitchen_x, depth)
            f.join("door", "Lobby", "Kitchen", 3)
            f.outer("window", "Kitchen", "rear", 2.5, at=1)
            f.outer("door", "Kitchen", "rear", 2.5, at=0)  # the way to the rear open space
        else:
            f.join("open", front_left, middle_room)
            f.outer("window", front_left, "front", 6)
            f.join("door", middle_room, front_right, 3)
            wash_line = rear_line + COMPACT_WASH_DEPTH
            f.room("Wash area", "other", 0, rear_line, kitchen_x, wash_line)
            f.room("Dining washroom", "bathroom", 0, wash_line, kitchen_x, depth)
            f.join("open", "Lobby", "Wash area", 3)
            f.join("door", "Wash area", "Dining washroom", 2.5)
            f.outer("window", "Dining washroom", "rear", 2)
        floors.append(f.build())

    tower_depth = mumty_max_area(category, block.width * block.depth) / ROOF_TOWER_WIDTH
    has_room = wanted.roof_room and tower_depth >= middle + ROOF_ROOM_DEPTH + WALL
    tower_width = ROOF_TOWER_WIDTH if has_room else lounge_x + WALL
    tower_end = rear_line + (ROOF_ROOM_DEPTH if has_room else 0)
    m = _FloorBuilder("mumty", Rect(left - WALL / 2, front + front_line - WALL / 2, tower_width,
                                    tower_end - front_line + WALL),
                      MUMTY_HEIGHT + has_room, MUMTY_HEIGHT - 1 + has_room, left, front)
    m.room("Stairs", "stairs", 0, front_line, lounge_x, stairs_end)
    m.room("Roof landing", "other", 0, stairs_end, lounge_x, rear_line)
    m.join("open", "Stairs", "Roof landing")
    if not has_room:
        m.outer("door", "Roof landing", "rear", 3)
        return floors + [m.build()]
    side_x = tower_width - WALL
    washroom_line = front_line + ROOF_WASHROOM_DEPTH
    m.room("Roof washroom", "bathroom", lounge_x, front_line, side_x, washroom_line)
    m.room("Roof lobby", "other", lounge_x, washroom_line, side_x, rear_line)
    m.room("Roof room", "habitable", 0, rear_line, side_x, tower_end)
    m.join("open", "Roof landing", "Roof lobby")
    m.join("door", "Roof lobby", "Roof washroom", 2.5)
    m.join("door", "Roof landing", "Roof room", 3)
    m._add("door", False, side_x, washroom_line, rear_line, 3, 0.5)  # out to the open roof
    m.outer("window", "Roof washroom", "front", 2)
    m.outer("window", "Roof room", "rear", 5)
    return floors + [m.build()]


def _compact_house_front_stairs(block: Rect, category: dict, rules: dict, wanted: RoomList) -> list[Floor]:
    """The compact house with the foot of the stairs at the front, next to the porch."""
    left, front, width, depth = _inside_walls(block)
    middle = COMPACT_STAIRS_DEPTH + COMPACT_LOBBY_DEPTH
    two_homes, own_door = wanted.homes == 2, wanted.stairs_entry == "own_door"
    lounge_x = COMPACT_STAIRS_WIDTH
    well_x = width - COMPACT_WELL_WIDTH
    porch_x = lounge_x + 3 + WALL   # reaches past the stairs for a 3 ft main door into the lounge
    front_line = _quarter(min((depth - middle) / 2, category["max_porch_sq_ft"] / (porch_x - WALL) + WALL))
    depth = min(depth, front_line + middle + MAX_BAND)
    stairs_front = front_line + COMPACT_LOBBY_DEPTH
    rear_line = front_line + middle
    toilet_line = front_line + COMPACT_TOILET_DEPTH
    well_end = toilet_line + COMPACT_WELL_DEPTH
    extra = width - (COMPACT_MIN_WIDTH - WALL)   # shared out on wider plots
    bed_x = _quarter(12 + extra * 0.5)
    kitchen_x = _quarter(bed_x + 5 + min(1, extra * 0.2))
    bath_front = rear_line + COMPACT_KITCHEN_LOBBY_DEPTH
    front_lounge_x = max(_quarter(width / 2), lounge_x + 4 + WALL)

    floors = []
    outline = Rect(block.x, block.y, block.width, depth + WALL)
    for level in ("ground", "first"):
        ground = level == "ground"
        f = _FloorBuilder(level, outline, FLOOR_HEIGHT, CEILING_HEIGHT, left, front)
        front_left, front_right = ("Car porch", "Drawing and dining") if ground else ("TV lounge", "Bedroom 2")
        middle_room = "TV lounge" if ground else "Dining room"
        toilet = "Guest toilet" if ground else "Bathroom 2"
        bed, bath = ("Bedroom 1", "Bathroom 1") if ground else ("Bedroom 3", "Bathroom 3")
        hall = ("Stair hall" if own_door else "Entrance hall") if ground else "Landing"
        # A second real kitchen makes a second home in the eyes of CDA.
        real_kitchen = ground or two_homes
        kitchen = "Kitchen" if real_kitchen else "Pantry"
        front_split = porch_x if ground else front_lounge_x

        f.room(front_left, "porch" if ground else "habitable", 0, 0, front_split, front_line)
        f.room(front_right, "habitable", front_split, 0, width, front_line)
        f.room(hall, "other", 0, front_line, lounge_x, stairs_front)
        f.room("Stairs", "stairs", 0, stairs_front, lounge_x, rear_line)
        f.room(middle_room, "habitable", lounge_x, front_line, well_x, rear_line)
        f.room(toilet, "bathroom", well_x, front_line, width, toilet_line)
        f.room("Air well", "air_well", well_x, toilet_line, width, well_end)
        f.room(bed, "habitable", 0, rear_line, bed_x, depth)
        f.room("Kitchen lobby", "other", bed_x, rear_line, kitchen_x, bath_front)
        f.room(bath, "bathroom", bed_x, bath_front, kitchen_x, depth)
        f.room(kitchen, "kitchen" if real_kitchen else "other", kitchen_x, well_end, width, depth)

        f.join("door", middle_room, bed, 3, at=1)
        f.join("door", bed, bath, 2.5)
        f.join("open", middle_room, "Kitchen lobby")
        f.join("door", "Kitchen lobby", kitchen, 2.5)
        f.join("door", front_right, toilet, 2.5)
        f.join("door", middle_room, toilet, 2.5)
        f.join("window", middle_room, "Air well", 5)
        f.join("window", toilet, "Air well", 2)
        f.outer("window", front_right, "front", 6)
        f.outer("window", bed, "rear", 6)
        f.outer("window", bath, "rear", 2)
        f.outer("window", kitchen, "rear", 2.5, at=1)
        if ground:
            f.outer("door", kitchen, "rear", 2.5, at=0)
            f.join("door", front_left, hall, 3)
            f.join("door", front_left, front_right, 3)   # guests go straight to their room
            f.join("open", front_right, middle_room, 5)
            if own_door:
                f.join("open", hall, "Stairs")
                f.join("door", front_left, middle_room, 3)   # the main door of the ground floor
                if not two_homes:
                    f.join("door", hall, middle_room, 3)
            elif two_homes:
                f.join("door", hall, "Stairs", 3, at=0)   # the front door of the upstairs home
                f.join("door", hall, middle_room, 3)      # and of the ground floor home
            else:
                f.join("open", hall, "Stairs")
                f.join("open", hall, middle_room)   # a partition here splits the house later
        else:
            f.join("open", hall, "Stairs")
            f.join("door" if two_homes else "open", hall, middle_room, 3)
            f.join("open", front_left, middle_room)
            f.join("door", middle_room, front_right, 3)
            f.outer("window", front_left, "front", 6)
        floors.append(f.build())

    tower_depth = mumty_max_area(category, block.width * block.depth) / ROOF_TOWER_WIDTH
    has_room = (wanted.roof_room and tower_depth >= middle + ROOF_ROOM_DEPTH + WALL
                and front_line >= ROOF_ROOM_DEPTH)
    side_x = ROOF_TOWER_WIDTH - WALL if has_room else lounge_x
    tower_front = front_line - (ROOF_ROOM_DEPTH if has_room else 0)
    m = _FloorBuilder("mumty", Rect(left - WALL / 2, front + tower_front - WALL / 2, side_x + WALL,
                                    rear_line - tower_front + WALL),
                      MUMTY_HEIGHT + has_room, MUMTY_HEIGHT - 1 + has_room, left, front)
    m.room("Roof landing", "other", 0, front_line, lounge_x, stairs_front)
    m.room("Stairs", "stairs", 0, stairs_front, lounge_x, rear_line)
    m.join("open", "Stairs", "Roof landing")
    if not has_room:
        m.outer("door", "Roof landing", "front", 3)
        return floors + [m.build()]
    washroom_line = rear_line - ROOF_WASHROOM_DEPTH
    m.room("Roof room", "habitable", 0, tower_front, side_x, front_line)
    m.room("Roof lobby", "other", lounge_x, front_line, side_x, washroom_line)
    m.room("Roof washroom", "bathroom", lounge_x, washroom_line, side_x, rear_line)
    m.join("open", "Roof landing", "Roof lobby")
    m.join("door", "Roof lobby", "Roof washroom", 2.5)
    m.join("door", "Roof landing", "Roof room", 3)
    m._add("door", False, side_x, front_line, washroom_line, 3, 0.5)  # out to the open roof
    m._add("window", False, side_x, washroom_line, rear_line, 2, 0.5)
    m.outer("window", "Roof room", "front", 5)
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

    typical, two_homes = wanted.style == "typical", wanted.homes == 2
    # Upstairs dining leaves the front room to the guests.
    drawing = "Drawing room" if typical and not two_homes else "Drawing and dining"
    side_room = _quarter(max(9.5, width * 0.32))      # a small room beside the rear bathroom
    big_side_room = _quarter((width - REAR_BATH_WIDTH) * 0.46)
    ground_side_room = big_side_room
    if two_homes:  # the family lounge must reach past the partition, for its door
        ground_side_room = min(big_side_room, width - REAR_BATH_WIDTH - wet_x - 3 - WALL)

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
    if two_homes:  # both families share the entrance; each has a front door off it
        entrance = "Stair lobby"
        g.room(entrance, "other", 0, passage_line, wet_x, rear_line)
        g.room("Passage", "other", wet_x, passage_line, width, rear_line)
        g.join("door", entrance, "Passage", 3)
        g.join("door", entrance, "Stairs", 3, at=0)
    else:
        entrance = "Passage"
        g.room("Passage", "other", 0, passage_line, width, rear_line)
        g.join("open", "Stairs", "Passage")
    if category["house_type"] == "detached":  # its porch must be open on two sides
        g._add("open", False, 0, 0, front_line, None, 0.5)
    g.join("door", "Car porch", "Hall", 3)
    g.join("door", "Car porch", drawing, 3.5, at=0.8)
    g.join("open", "Hall", entrance)
    g.join("door", drawing, "Guest toilet", 2.5)
    g.join("door", drawing, "Kitchen", 3)
    g.join("door", "Store", "Kitchen", 2.5)
    g.join("door", "Kitchen", "Passage", 3)
    g.join("window", "Guest toilet", "Air well", 2)
    g.join("window", "Kitchen", "Air well", 3)
    g.outer("window", drawing, "front", 8)
    if typical:
        _rear_row(g, "Family lounge", "Bedroom 1", ground_side_room, "Bathroom 1", ["Bedroom 1"],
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
    lobby_start, lobby_x = kitchen_x, kitchen_x + 4.5
    if two_homes:  # the kitchen takes the place beside the air well, for its window
        lobby_start, lobby_x = width - 4, width
        f.room("Kitchen", "kitchen", kitchen_x, front_line, lobby_start, passage_line)
        f.join("door", "Kitchen", "Passage", 3)
        f.join("window", "Kitchen", "Air well", 3)
    elif width - lobby_x >= 5:
        f.room(dressing_b, "other", lobby_x, front_line, width, passage_line)
        f.join("door", bed_b, dressing_b, 2.5)
    else:
        lobby_x = width
    f.room("Lobby", "other", lobby_start, front_line, lobby_x, passage_line)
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
