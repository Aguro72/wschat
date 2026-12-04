# config/urls.py
from django.contrib import admin
from django.urls import path
from chat.views import index, room

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', index, name='index'),
    path('<slug:room_name>/', room, name='room'),
]
