from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("projects", "0010_project_avatar")]
    operations = [migrations.AddField(model_name="project", name="cover_id", field=models.PositiveSmallIntegerField(null=True, blank=True))]
