from django.contrib import admin
from django.urls import path
from chat.views import index, room, private_chat, login_view, signup_view, logout_view
from chat import api_views
from django.http import JsonResponse

def health_check(request):
    return JsonResponse({"status": "ok"})

urlpatterns = [
    path('admin/', admin.site.urls),
    path("health/", health_check, name="health_check"),
    path('login/', login_view, name='login'),
    path('signup/', signup_view, name='signup'),
    path('logout/', logout_view, name='logout'),
    path('dm/<str:target_username>/', private_chat, name='private_chat'),
    path('', index, name='index'),
    path('<slug:room_name>/', room, name='room'),
    path("api/login/", api_views.api_login, name="api_login"),
    path("api/signup/", api_views.api_signup, name="api_signup"),
    path("api/users/", api_views.api_users, name="api_users"),
    path("api/ws-token/", api_views.api_ws_token, name="api_ws_token"),
]
