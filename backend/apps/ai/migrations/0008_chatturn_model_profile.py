from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('ai','0007_generationevent_general_mode')]
    operations = [migrations.AddField(model_name='chatturn',name='model_profile',
        field=models.CharField(blank=True,default='',max_length=12,choices=[('base_rag','Base RAG'),('tuned_rag','Noob 1.0')]))]
