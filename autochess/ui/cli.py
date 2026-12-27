import chess
from autochess.ai import coach, engine
from autochess.core import board, game, reconciliation, simulation
from autochess.storage import game_history
from autochess.training import openings, puzzles


PLAYING = "PLAYING"
RECOVERY = "RECOVERY"


def displayGameOutcome(outcome):
    reasonNames = {
        "CHECKMATE": "Checkmate",
        "STALEMATE": "Stalemate",
        "INSUFFICIENT_MATERIAL": "Insufficient material",
        "FIVEFOLD_REPETITION": "Fivefold repetition",
        "SEVENTYFIVE_MOVES": "75-move rule",
        "THREEFOLD_REPETITION": "Threefold repetition (claimed)",
        "FIFTY_MOVES": "50-move rule (claimed)"
    }
    reason = reasonNames.get(outcome["reason"], outcome["reason"])

    print("\nGame over:", reason)
    if outcome["winner"] is None:
        print("Draw.")
    else:
        print(outcome["winner"], "wins!")
    print("Result:", outcome["result"])


def displayPhysicalState(physicalBoard, gameBoard):
    print("\nPhysical board:")
    board.displayBoard(physicalBoard)
    mismatchDetails = reconciliation.getMismatchDetails(physicalBoard, gameBoard)
    print("Remaining differences:", [mismatch["square"] for mismatch in mismatchDetails])

    for mismatch in mismatchDetails:
        print(f"{mismatch['square']}: Expected {mismatch['expected']}, detected {mismatch['actual']}")

    return mismatchDetails


def restorePhysicalBoard(physicalBoard, gameBoard):
    reconciliation.restorePhysicalBoard(physicalBoard, gameBoard)


def recoverBoard(physicalBoard, gameBoard):
    manualMode = False

    while True:
        if not manualMode:
            print("\nState:", RECOVERY)
            print("1. Restore the board (default)")
            print("2. Correct pieces manually")
            print("3. Quit")
            choice = input("Select an option [1]: ").strip().lower()

            if choice in ("", "1", "restore"):
                restorePhysicalBoard(physicalBoard, gameBoard)
            elif choice in ("2", "manual"):
                manualMode = True
                continue
            elif choice in ("3", "quit"):
                return False
            else:
                print("Invalid option. Choose 1, 2, or 3.")
                continue
        else:
            print("\nManual recovery commands: place <square> <piece>, remove <square>, back, quit")
            command = input("Recovery command: ").strip().split()

            if len(command) == 1 and command[0].lower() == "quit":
                return False

            if len(command) == 1 and command[0].lower() == "back":
                manualMode = False
                continue

            try:
                if len(command) == 3 and command[0].lower() == "place":
                    # Preserve the piece's case: P is white, p is black.
                    board.placePiece(physicalBoard, command[1].lower(), command[2])
                elif len(command) == 2 and command[0].lower() == "remove":
                    board.removePiece(physicalBoard, command[1].lower())
                else:
                    print("Invalid recovery command. Use place, remove, back, or quit.")
                    continue
            except ValueError as error:
                print(error)
                continue

        if not displayPhysicalState(physicalBoard, gameBoard):
            print("Board synchronized. Resuming game.")
            return True


def displayMoveHistory(gameBoard):
    history = game_history.formatMoveHistory(gameBoard)
    print("\nMove history:", history or "No moves committed.")


def formatEvaluation(analysis):
    outcome = analysis["outcome"]
    if outcome is not None:
        result = "Draw" if outcome["winner"] is None else f"{outcome['winner']} wins"
        return f"{result} ({outcome['reason']})"

    mateIn = analysis["mateIn"]
    if mateIn is not None:
        color = "White" if mateIn > 0 else "Black"
        return f"{color} mate in {abs(mateIn)}"

    centipawns = analysis["centipawns"]
    advantage = "White advantage" if centipawns > 0 else "Black advantage" if centipawns < 0 else "Equal evaluation"
    return f"{centipawns / 100:+.2f} ({advantage})"


def displayCoachingResult(result):
    color = "White" if result["playerColor"] == chess.WHITE else "Black"
    print(f"\nCoaching ({color}): {result['moveSan']} ({result['move'].uci()})")
    print("Classification:", result["classification"])
    print("Evaluation before:", formatEvaluation(result["before"]))
    print("Evaluation after: ", formatEvaluation(result["after"]))
    if result["centipawnLoss"] is not None:
        print("Estimated centipawn loss:", result["centipawnLoss"])
    else:
        print("Centipawn loss: Not applicable (mate/result)")
    if result["bestMoveSan"] is not None:
        print("Best move before:", result["bestMoveSan"])
    print("Feedback:", result["feedback"])
    if result["advice"] is not None:
        print("Advice:", result["advice"])
    print("Move grades are estimates based on time-limited engine searches.")
    print("Evaluation is from White's perspective (positive = White, negative = Black).")


def displayAnalysis(gameBoard, stockfish=None, review=False, coaching=False, humanColor=None,
                    coachingCache=None):
    # Two-player games start an engine only when analysis is requested.
    if coaching:
        reviewBoard = coach.getReviewBoard(gameBoard, humanColor)
        if reviewBoard is None:
            print("No committed move to coach yet.")
            return

        # Include the starting position and all moves up to the reviewed move.
        # This key remains the same after the opponent replies.
        cacheKey = (reviewBoard.root().fen(), tuple(reviewBoard.move_stack))
        if coachingCache is not None and cacheKey in coachingCache:
            print("Showing previous coaching result for this move.")
            displayCoachingResult(coachingCache[cacheKey])
            return
    if review and not gameBoard.move_stack:
        print("No committed move to review yet.")
        return

    analysisEngine = stockfish
    try:
        if analysisEngine is None:
            analysisEngine = engine.startEngine()

        print("Stockfish is analyzing...")
        if coaching:
            result = coach.coachLastMove(analysisEngine, reviewBoard)
            if coachingCache is not None:
                coachingCache[cacheKey] = result
            displayCoachingResult(result)
            return
        elif review:
            result = engine.analyzeLastMove(analysisEngine, gameBoard)
            color = "White" if result["playerColor"] == chess.WHITE else "Black"
            print(f"\nLast move ({color}): {result['moveSan']} ({result['move'].uci()})")
            print("Evaluation before:", formatEvaluation(result["before"]))
            print("Evaluation after: ", formatEvaluation(result["after"]))
            if result["bestMoveSan"] is not None:
                print("Best move before:", result["bestMoveSan"])
        else:
            result = engine.analyzePosition(analysisEngine, gameBoard)
            print("\nEvaluation:", formatEvaluation(result))
            if result["bestMove"] is not None:
                move = result["bestMove"]
                print(f"Best move: {gameBoard.san(move)} ({move.uci()})")
            if result["depth"] is not None:
                print("Search depth:", result["depth"])

        print("Evaluation is from White's perspective (positive = White, negative = Black).")
    except (OSError, RuntimeError, ValueError) as error:
        print("Unable to analyze position:", error)
    finally:
        if stockfish is None and analysisEngine is not None:
            try:
                engine.stopEngine(analysisEngine)
            except (OSError, RuntimeError) as error:
                print("Unable to stop analysis engine:", error)


def runGame(gameBoard=None, stockfish=None, humanColor=chess.WHITE, thinkTime=0.5,
            saveDirectory=None, difficulty=None):
    # The optional board lets tests start from specific legal chess positions.
    if gameBoard is None:
        gameBoard = chess.Board()

    physicalBoard = board.createBoard()
    restorePhysicalBoard(physicalBoard, gameBoard)
    state = PLAYING
    pendingEngineMove = None
    finalOutcome = None
    coachingCache = {}

    print("Physical board:")
    board.displayBoard(physicalBoard)

    print("\nLogical game board:")
    print(gameBoard)

    while True:
        # Recovery permits physical corrections, never logical moves.
        if state == RECOVERY:
            if not recoverBoard(physicalBoard, gameBoard):
                break
            state = PLAYING
            continue

        # Check only the committed logical position, never an unconfirmed move.
        outcome = game.getGameOutcome(gameBoard)
        if outcome is not None:
            finalOutcome = outcome
            displayGameOutcome(outcome)
            break

        print("\nTurn:", "White" if gameBoard.turn == chess.WHITE else "Black")

        if stockfish is not None and gameBoard.turn != humanColor:
            # Keep the same engine reply pending across incorrect placements and recovery.
            if pendingEngineMove is None:
                print("Stockfish is thinking...")
                try:
                    pendingEngineMove = engine.getEngineMove(stockfish, gameBoard, thinkTime)
                    if pendingEngineMove is None or pendingEngineMove not in gameBoard.legal_moves:
                        raise RuntimeError("Stockfish did not return a legal move.")
                except (OSError, RuntimeError, ValueError) as error:
                    print("Stockfish error:", error)
                    print("Logical board unchanged. Ending the game.")
                    break

            print(f"Stockfish selected: {gameBoard.san(pendingEngineMove)} ({pendingEngineMove.uci()})")
            physicalMove = input("Press Enter to simulate, enter a UCI move, history/analyze/review/coach, or quit: ").strip().lower()

            if physicalMove == "quit":
                break
            if physicalMove == "history":
                displayMoveHistory(gameBoard)
                continue
            if physicalMove in ("analyze", "review", "coach"):
                displayAnalysis(gameBoard, stockfish, review=physicalMove == "review",
                                coaching=physicalMove == "coach", humanColor=humanColor,
                                coachingCache=coachingCache)
                continue

            if not physicalMove:
                physicalMove = pendingEngineMove.uci()

            if len(physicalMove) not in (4, 5):
                print("Invalid move. Enter a UCI move such as e7e5 or press Enter.")
                continue

            try:
                description = simulation.simulatePhysicalMove(
                    physicalBoard, gameBoard, physicalMove[:2], physicalMove[2:4], physicalMove[4:] or None
                )
            except ValueError as error:
                print(error)
                continue

            if description is not None:
                print(description)

            # A different legal move is not an acceptable Stockfish reply.
            detectedMove = reconciliation.detectMove(physicalBoard, gameBoard)
            if detectedMove == pendingEngineMove:
                gameBoard.push(detectedMove)
                print("Stockfish move committed:", detectedMove)
                pendingEngineMove = None
            else:
                print("Physical placement does not match Stockfish's selected move. Logical board unchanged.")

            if displayPhysicalState(physicalBoard, gameBoard):
                state = RECOVERY
                print("Entering recovery mode. Restore the physical board to continue.")

            continue

        claimableDraw = game.getClaimableDraw(gameBoard)
        if claimableDraw is not None:
            print("A draw claim is available. Enter 'claim draw' to claim it.")

        startSquare = input("Enter starting square (or history/analyze/review/coach/quit/claim draw): ").strip().lower()

        if startSquare == "quit":
            break

        if startSquare == "history":
            displayMoveHistory(gameBoard)
            continue

        if startSquare in ("analyze", "review", "coach"):
            displayAnalysis(gameBoard, stockfish, review=startSquare == "review",
                            coaching=startSquare == "coach",
                            humanColor=humanColor if stockfish is not None else None,
                            coachingCache=coachingCache)
            continue

        if startSquare in ("claim draw", "claim"):
            if claimableDraw is None:
                print("No draw claim is available in the current position.")
                continue

            finalOutcome = claimableDraw
            displayGameOutcome(finalOutcome)
            break

        endSquare = input("Enter destination square: ").strip().lower()

        promotion = None
        promotionChoices = simulation.getPromotionChoices(gameBoard, startSquare, endSquare)

        if promotionChoices:
            while True:
                promotion = input("Promote to q, r, b, or n [q] (or cancel): ").strip().lower() or "q"
                if promotion == "cancel" or promotion in promotionChoices:
                    break
                print("Invalid promotion choice. Enter q, r, b, or n.")

            if promotion == "cancel":
                print("Promotion cancelled. Boards unchanged.")
                continue

        # Simulate the complete physical movement without committing the game state.
        try:
            description = simulation.simulatePhysicalMove(physicalBoard, gameBoard, startSquare, endSquare, promotion)
        except ValueError as error:
            print(error)
            continue

        if description is not None:
            print(description)

        # Identify the move from the resulting physical placement.
        detectedMove = reconciliation.detectMove(physicalBoard, gameBoard)

        if detectedMove is not None:
            print("Detected move:", detectedMove)
            confirmation = input("Confirm move? (y/n): ").strip().lower()

            if confirmation in ("y", "yes"):
                gameBoard.push(detectedMove)
                print("Move committed:", detectedMove)
            else:
                print("Move not committed. Restore the physical board.")
        elif reconciliation.compareBoards(physicalBoard, gameBoard) == []:
            print("Physical board matches the logical board. No move committed.")
        else:
            print("No matching legal move detected. Logical board unchanged.")

        mismatchDetails = displayPhysicalState(physicalBoard, gameBoard)

        if mismatchDetails:
            state = RECOVERY
            print("Entering recovery mode. Restore the physical board to continue.")

    displayMoveHistory(gameBoard)

    # Save only sessions with committed moves or an official result.
    if saveDirectory is not None and (gameBoard.move_stack or finalOutcome is not None):
        whiteName, blackName = "White", "Black"
        if stockfish is not None:
            engineName = stockfish.id.get("name", "Stockfish")
            whiteName, blackName = ("Human", engineName) if humanColor == chess.WHITE else (engineName, "Human")

        try:
            filePath = game_history.saveGame(gameBoard, finalOutcome, whiteName, blackName,
                                             difficulty, directory=saveDirectory)
            print("Game saved:", filePath)
        except OSError as error:
            print("Unable to save game:", error)

    print("Game ended.")
    return physicalBoard, gameBoard


def selectDifficulty():
    difficultyNames = list(engine.DIFFICULTY_PRESETS)
    defaultNumber = str(difficultyNames.index(engine.DEFAULT_DIFFICULTY) + 1)

    while True:
        print("\nChoose a Stockfish difficulty:")
        for number, name in enumerate(difficultyNames, start=1):
            defaultLabel = " (default)" if name == engine.DEFAULT_DIFFICULTY else ""
            print(f"{number}. {name.title()}{defaultLabel}")

        choice = input(f"Select difficulty [{defaultNumber}]: ").strip().lower() or defaultNumber

        if choice in difficultyNames:
            return choice
        if choice in [str(number) for number in range(1, len(difficultyNames) + 1)]:
            return difficultyNames[int(choice) - 1]

        print("Invalid difficulty. Choose one of the listed presets.")


def main(saveDirectory=game_history.GAMES_DIRECTORY):
    while True:
        print("\nAutoChess")
        print("1. Play against Stockfish (default)")
        print("2. Two-player game")
        print("3. Tactical puzzles")
        print("4. Opening practice")
        print("5. Quit")
        choice = input("Select a game mode [1]: ").strip().lower()

        if choice in ("5", "quit"):
            return

        if choice == "4":
            openings.runTrainer()
            continue

        if choice == "3":
            puzzles.runTrainer()
            continue

        if choice == "2":
            runGame(saveDirectory=saveDirectory)
            return

        if choice not in ("", "1"):
            print("Invalid option. Choose 1, 2, 3, 4, or 5.")
            continue

        difficulty = selectDifficulty()

        while True:
            color = input("Choose your color: white or black [white]: ").strip().lower()
            if color in ("", "w", "white", "b", "black"):
                break
            print("Invalid color. Enter white or black.")

        humanColor = chess.BLACK if color in ("b", "black") else chess.WHITE

        try:
            stockfish = engine.startEngine()
        except (OSError, RuntimeError) as error:
            print("Unable to start Stockfish:", error)
            print("Check the executable or select the two-player game.")
            continue

        try:
            try:
                skillLevel = engine.configureDifficulty(stockfish, difficulty)
            except (OSError, RuntimeError, ValueError) as error:
                print("Unable to configure Stockfish difficulty:", error)
                continue

            print("Playing against", stockfish.id.get("name", "Stockfish"))
            print(f"Difficulty: {difficulty.title()} (Stockfish skill {skillLevel}/20)")
            runGame(stockfish=stockfish, humanColor=humanColor, saveDirectory=saveDirectory,
                    difficulty=difficulty)
        finally:
            engine.stopEngine(stockfish)

        return


if __name__ == "__main__":
    main()
