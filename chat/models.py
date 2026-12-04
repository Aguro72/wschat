from django.db import models


class Message(models.Model):
    room_name = models.CharField(max_length=100, db_index=True)
    username = models.CharField(max_length=100)
    content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

    def __str__(self):
        return f'[{self.room_name}] {self.username}: {self.content[:30]}'
