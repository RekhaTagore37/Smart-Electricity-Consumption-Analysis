"""Flask CLI commands: `flask create-admin`, `flask seed-tariffs`."""
import click

from app.extensions import db
from app.models import ROLE_ADMIN, Household, TariffPlan, User
from app.services import billing


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        """Create an administrator account (or promote an existing user)."""
        from app.utils import validators as v

        try:
            email = v.email({"email": email})
            v.password({"password": password})
        except v.ValidationError as exc:
            raise click.ClickException(str(exc)) from None
        user = User.query.filter_by(email=email).first()
        if user:
            user.role = ROLE_ADMIN
            click.echo(f"Promoted existing user {email} to admin.")
        else:
            user = User(name=name.strip(), email=email, role=ROLE_ADMIN)
            click.echo(f"Created admin {email}.")
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        if user.households.count() == 0:  # admins can also track their own consumption
            plan = billing.default_plan()
            db.session.add(Household(user_id=user.id, name="My Home", state="Telangana",
                                     threshold_units=app.config["DEFAULT_THRESHOLD_UNITS"],
                                     tariff_plan_id=plan.id if plan else None))
        db.session.commit()

    @app.cli.command("import-dataset")
    @click.argument("path", type=click.Path(exists=True, dir_okay=False))
    @click.option("--name", required=True, help="Dataset name shown in the app")
    def import_dataset(path, name):
        """Clean and import a long-format CSV/XLSX (same pipeline as the upload wizard)."""
        import shutil
        import uuid
        from pathlib import Path

        from app.services import datasets, preprocessing

        src = Path(path)
        token = f"{uuid.uuid4().hex}{src.suffix.lower()}"
        Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
        shutil.copy(src, Path(app.config["UPLOAD_DIR"]) / token)
        mapping = preprocessing.detect_mapping(list(preprocessing.read_table(src).columns))
        try:
            ds = datasets.import_dataset(token, name, src.name, mapping, None)
        except preprocessing.DatasetError as exc:
            raise click.ClickException(str(exc)) from None
        click.echo(f"Imported dataset #{ds.id}: {ds.row_count} monthly rows, {ds.region_count} regions.")
        click.echo(f"Preprocessing report: {ds.summary}")

    @app.cli.command("train")
    @click.option("--dataset-id", "dataset_ids", type=int, multiple=True, required=True)
    @click.option("--no-households", is_flag=True, help="Exclude household readings")
    def train(dataset_ids, no_households):
        """Train a model run in the foreground (same pipeline as the admin UI)."""
        from app.models import ModelRun
        from app.services import forecasting, training_jobs

        run = ModelRun(params=forecasting.validate_params({}), dataset_ids=list(dataset_ids),
                       include_households=not no_households)
        db.session.add(run)
        db.session.commit()
        click.echo(f"Training run #{run.id}…")
        training_jobs._execute(app, run.id)
        db.session.refresh(run)
        if run.status != "completed":
            raise click.ClickException(f"Run #{run.id} failed: {run.error}")
        for variant, m in run.metrics.items():
            click.echo(f"  {variant:16s} MAE={m['MAE']}  RMSE={m['RMSE']}  MAPE={m['MAPE']}%  R2={m['R2']}  n={m['n']}")
        click.echo(f"Run #{run.id} completed{' and is active' if run.is_active else ''}.")

    @app.cli.command("seed-tariffs")
    def seed_tariffs():
        """Insert the Telangana LT-I domestic tariff if it does not exist."""
        if TariffPlan.query.filter_by(name=billing.TELANGANA_DOMESTIC["name"]).first():
            click.echo("Telangana tariff already present.")
            return
        billing.save_plan(billing.TELANGANA_DOMESTIC)
        db.session.commit()
        click.echo("Seeded Telangana LT-I Domestic tariff (verify rates against the current tariff order).")
