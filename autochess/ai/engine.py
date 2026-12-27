import chess
import chess.engine
import math
from pathlib import Path

from autochess.core import game
from autochess.paths import ENGINES_DIRECTORY

STOCKFISH_PATH = (
    ENGINES_DIRECTORY
    / "stockfish"
    / "stockfish"
    / "stockfish-windows-x86-64-universal.exe"
)

DIFFICULTY_PRESETS = {
    "beginner": 0,
    "casual": 5,
    "intermediate": 10,
    "advanced": 15,
    "maximum": 20
}

DEFAULT_DIFFICULTY = "casual"
DEFAULT_ANALYSIS_TIME = 1.0


def startEngine(enginePath=STOCKFISH_PATH):
    enginePath = Path(enginePath)
    if not enginePath.is_file():
        raise FileNotFoundError(f"Stockfish executable not found: {enginePath}")

    return chess.engine.SimpleEngine.popen_uci(str(enginePath))


def configureDifficulty(engine, difficulty):
    if difficulty not in DIFFICULTY_PRESETS:
        raise ValueError("Unknown Stockfish difficulty preset.")

    skillLevel = DIFFICULTY_PRESETS[difficulty]
    skillOption = engine.options.get("Skill Level")
    limitOption = engine.options.get("UCI_LimitStrength")

    # Check the engine's advertised options rather than assuming support.
    if skillOption is None or skillOption.type != "spin" or limitOption is None or limitOption.type != "check":
        raise RuntimeError("This Stockfish executable does not support the required strength options.")

    if skillOption.min is None or skillOption.max is None or not skillOption.min <= skillLevel <= skillOption.max:
        raise RuntimeError("The selected skill level is not supported by this Stockfish executable.")

    # Elo limiting takes precedence over Skill Level, so explicitly disable it.
    engine.configure({"UCI_LimitStrength": False, "Skill Level": skillLevel})
    return skillLevel


def getEngineMove(engine, gameBoard, thinkTime=0.5):
    if not isinstance(thinkTime, (int, float)) or not math.isfinite(thinkTime) or thinkTime <= 0:
        raise ValueError("Stockfish think time must be a positive number of seconds.")

    if gameBoard.is_game_over(claim_draw=False):
        return None

    # Request a recommendation without committing it to the logical board.
    result = engine.play(gameBoard, chess.engine.Limit(time=thinkTime))

    if result.move is None or result.move not in gameBoard.legal_moves:
        raise RuntimeError("Stockfish did not return a legal move.")

    return result.move


def analyzePosition(engine, gameBoard, thinkTime=DEFAULT_ANALYSIS_TIME):
    """Evaluate the position from White's perspective without playing a move."""
    if (isinstance(thinkTime, bool) or not isinstance(thinkTime, (int, float))
            or not math.isfinite(thinkTime) or thinkTime <= 0):
        raise ValueError("Stockfish analysis time must be a positive number of seconds.")

    # A completed game has an exact result, not an estimated pawn advantage.
    outcome = game.getGameOutcome(gameBoard)
    if outcome is not None:
        return {"centipawns": 0 if outcome["winner"] is None else None,
                "mateIn": None, "bestMove": None, "depth": None, "outcome": outcome}

    # Use full-strength analysis regardless of the opponent's selected difficulty.
    # python-chess applies these options to this request only, restoring the
    # configured playing options for subsequent engine commands.
    info = engine.analyse(gameBoard, chess.engine.Limit(time=thinkTime),
                          options={"UCI_LimitStrength": False, "Skill Level": 20})
    score = info.get("score")
    if not isinstance(score, chess.engine.PovScore):
        raise RuntimeError("Stockfish did not return a position evaluation.")

    # Always use White's perspective, even when Black is to move.
    whiteScore = score.white()
    centipawns = whiteScore.score()
    mateIn = whiteScore.mate()
    if centipawns is None and (mateIn is None or mateIn == 0):
        raise RuntimeError("Stockfish returned an invalid evaluation for an active game.")

    # The first move of the principal variation is Stockfish's recommendation.
    bestLine = info.get("pv")
    if not bestLine or bestLine[0] not in gameBoard.legal_moves:
        raise RuntimeError("Stockfish did not return a legal analysis move.")

    return {"centipawns": centipawns, "mateIn": mateIn, "bestMove": bestLine[0],
            "depth": info.get("depth"), "outcome": None}


def analyzeLastMove(engine, gameBoard, thinkTime=DEFAULT_ANALYSIS_TIME):
    """Compare the positions immediately before and after the last committed move."""
    if not gameBoard.move_stack:
        return None

    # Pop only from an independent copy. Keep the history for repetition rights.
    previousBoard = gameBoard.copy()
    move = previousBoard.pop()
    moveSan = previousBoard.san(move)
    before = analyzePosition(engine, previousBoard, thinkTime)
    after = analyzePosition(engine, gameBoard, thinkTime)

    bestMove = before["bestMove"]
    return {"move": move, "moveSan": moveSan, "playerColor": previousBoard.turn,
            "before": before, "after": after,
            "bestMoveSan": previousBoard.san(bestMove) if bestMove is not None else None}


def stopEngine(engine):
    try:
        engine.quit()
    except chess.engine.EngineTerminatedError:
        # The process has already exited; close the remaining connection.
        engine.close()


if __name__ == "__main__":
    engine = startEngine()
    try:
        gameBoard = chess.Board()
        move = getEngineMove(engine, gameBoard)
        print("Stockfish recommends:", move)
        analysis = analyzePosition(engine, gameBoard)
        print("Position evaluation (centipawns):", analysis["centipawns"])
        print("Analysis best move:", analysis["bestMove"])
    finally:
        stopEngine(engine)
