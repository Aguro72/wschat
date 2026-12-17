from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, get_user_model
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from .models import Message

User = get_user_model()
RESERVED_ROOMS = {'login', 'signup', 'logout', 'admin', 'ws', 'static', 'dm'}


def get_dm_room_name(user_a_id, user_b_id):
    low, high = sorted([int(user_a_id), int(user_b_id)])
    return f'dm_{low}_{high}'


def is_allowed_in_room(user, room_name):
    if not room_name.startswith('dm_'):
        return True  # Public/group room
    parts = room_name.split('_')
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        return False
    allowed_ids = {int(parts[1]), int(parts[2])}
    return user.id in allowed_ids and int(parts[1]) < int(parts[2])


def get_engaged_dm_user_ids(user_id):
    """Return user IDs that have at least one saved message in a DM room with user_id."""
    dm_rooms = (
        Message.objects.filter(room_name__startswith='dm_')
        .values_list('room_name', flat=True)
        .distinct()
    )
    engaged_ids = set()
    for r in dm_rooms:
        parts = r.split('_')
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            id1, id2 = int(parts[1]), int(parts[2])
            if id1 == user_id:
                engaged_ids.add(id2)
            elif id2 == user_id:
                engaged_ids.add(id1)
    return engaged_ids


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('index')
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('index')
    else:
        form = UserCreationForm()
    return render(request, 'chat/signup.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('index')
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            next_url = request.GET.get('next') or 'index'
            return redirect(next_url)
    else:
        form = AuthenticationForm()
    return render(request, 'chat/login.html', {'form': form})


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required(login_url='login')
def index(request):
    # Open the most recent DM if user has chatted before, otherwise open 'lobby'
    engaged_ids = get_engaged_dm_user_ids(request.user.id)
    first_user = User.objects.filter(id__in=engaged_ids).order_by('username').first()
    if first_user:
        return redirect('private_chat', target_username=first_user.username)
    return redirect('room', room_name='lobby')


@login_required(login_url='login')
def private_chat(request, target_username):
    target_user = get_object_or_404(User, username=target_username)
    if target_user.id == request.user.id:
        return redirect('index')
    dm_room = get_dm_room_name(request.user.id, target_user.id)
    return redirect('room', room_name=dm_room)


@login_required(login_url='login')
def room(request, room_name):
    if room_name.lower() in RESERVED_ROOMS:
        return redirect('index')
    if not is_allowed_in_room(request.user, room_name):
        return HttpResponseForbidden('You do not have permission to access this private chat.')

    chat_title = f'# {room_name}'
    is_private = False
    active_dm_user = None

    if room_name.startswith('dm_'):
        is_private = True
        _, id1, id2 = room_name.split('_')
        other_id = int(id2) if int(id1) == request.user.id else int(id1)
        other_user = get_object_or_404(User, id=other_id)
        active_dm_user = other_user
        chat_title = f'@{other_user.username}'

    engaged_ids = get_engaged_dm_user_ids(request.user.id)
    if active_dm_user:
        engaged_ids.add(active_dm_user.id)

    other_users = User.objects.filter(id__in=engaged_ids).order_by('username')

    return render(request, 'chat/room.html', {
        'room_name': room_name,
        'chat_title': chat_title,
        'is_private': is_private,
        'other_users': other_users,
        'active_dm_user': active_dm_user,
    })
