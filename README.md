# Terminal Pinball

A fully playable pinball game that runs in your terminal, built with Python and `curses`.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

```
+----------------------------------------+
|          *               *             |
|     *         *     *         *        |
|                   *                    |
|          *               *             |
|                                        |
|    \                           /       |
|     \                         /        |
|                                        |
|      (======     ======)               |
+----------------------------------------+
 Score:     850   Lives:[###]  [Z]=Left  [/]=Right
```

## Requirements

- Python 3.8+
- **Windows only:** `windows-curses` (macOS and Linux have curses built in)

## Installation

```bash
# Clone the repo
git clone https://https://github.com/rlndr/clipinball.git
cd clipinball

# Create and activate a virtual environment (recommended)
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

# Install dependencies (Windows only)
pip install windows-curses
```

## Running the Game

```bash
python pinball.py
```

> Your terminal must be at least **42 columns × 24 rows**. If it's too small the game will tell you and exit.

## Controls

| Key | Action |
|-----|--------|
| `Z` | Left flipper |
| `/` | Right flipper |
| `Space` | Launch ball |
| `Q` | Quit |

## How to Play

1. Run `python pinball.py` and press **Space** to launch the ball.
2. Use **Z** and **/** to activate the left and right flippers and keep the ball in play.
3. Aim the ball at the bumpers (`*`) to score points:
   - Corner bumpers — **100 pts**
   - Side bumpers — **150–200 pts**
   - Centre bumper — **500 pts**
4. A flashing `O` means the bumper was just hit.
5. If the ball slips past both flippers it drains and you lose a life.
6. You start with **3 lives**. The game ends when all lives are gone.

### Tips

- **Timing matters** — hit the flipper just as the ball reaches it for the best angle.
- **Aim for the centre bumper** — it's worth 500 points per hit.
- Chain bumper hits quickly to rack up a high score.
- The angled gutter guides funnel the ball toward the flippers, but won't save you if you're too slow!

## Project Structure

```
.
├── pinball.py   # Game source
└── README.md
```

## License

MIT
