import uuid
from django.db import models
from django.contrib.auth.models import User

class News(models.Model):
    CATEGORY_CHOICES = [
        ('transfer', 'Transfer'),
        ('update', 'Update'),
        ('exclusive', 'Exclusive'),
        ('match', 'Match'),
        ('rumor', 'Rumor'),
        ('analysis', 'Analysis'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True)
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=255)
    content = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='update')
    thumbnail = models.URLField(blank=True, null=True)
    news_views = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    is_featured = models.BooleanField(default=False)
    likes = models.ManyToManyField(User, related_name='liked_news', blank=True)

    def __str__(self):
        return self.title

    @property
    def is_news_hot(self):
        return self.news_views > 20

    def increment_views(self):
        self.news_views += 1
        self.save(update_fields=['news_views'])

    def toggle_like(self, user):
        if not user or not user.is_authenticated:
            return False

        if self.likes.filter(pk=user.pk).exists():
            self.likes.remove(user)
            return False

        self.likes.add(user)
        return True

    def like_count(self):
        return self.likes.count()

    def is_liked_by(self, user):
        if not user or not getattr(user, "is_authenticated", False):
            return False
        return self.likes.filter(pk=user.pk).exists()

