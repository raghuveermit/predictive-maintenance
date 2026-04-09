import sys
from pathlib import Path


def main() -> None:
    """Run initial model training."""
    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    from ml.model import train_initial_model

    train_initial_model()


if __name__ == "__main__":
    main()
