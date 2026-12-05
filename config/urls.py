# config/urls.py
from django.contrib import admin
from django.urls import path
from chat.views import index, room, private_chat, login_view, signup_view, logout_view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('login/', login_view, name='login'),
    path('signup/', signup_view, name='signup'),
    path('logout/', logout_view, name='logout'),
    path('dm/<str:target_username>/', private_chat, name='private_chat'),
    path('', index, name='index'),
    path('<slug:room_name>/', room, name='room'),
]
