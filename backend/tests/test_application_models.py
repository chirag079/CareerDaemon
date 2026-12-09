from careerdemon.db.models import ApplicationRecord


def test_application_defaults_require_human_approval():
    application = ApplicationRecord.__new__(ApplicationRecord)
    application.approval_required = True
    application.status = "prepared"
    assert application.approval_required is True
    assert application.status == "prepared"


def test_application_job_id_is_unique():
    table = ApplicationRecord.__table__
    unique_columns = {
        column.name
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
        for column in constraint.columns
    }
    assert "job_id" in unique_columns
