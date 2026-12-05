import base64
import hashlib
import hmac
import json
import os
import time
from urllib.parse import parse_qs
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from .models import Message

WSCHAT_SHARED_SECRET = os.environ.get('WSCHAT_SHARED_SECRET', 'change-me-in-prod')

ONLINE_USERS = {}   


def verify_wschat_token(token: str, expected_room: str):
    try:
        b64, sig = token.split('.', 1)
        expected_sig = hmac.new(
            WSCHAT_SHARED_SECRET.encode('utf-8'),
            b64.encode('ascii'),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return None
        payload = json.loads(base64.urlsafe_b64decode(b64.encode('ascii')).decode('utf-8'))
        if payload.get('exp', 0) < time.time():
            return None
        if payload.get('r') != expected_room:
            return None
        return payload.get('u')
    except Exception:
        return None


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_name = self.scope['url_route']['kwargs']['room_name']
        query_params = parse_qs(self.scope['query_string'].decode())
        token = query_params.get('token', [None])[0]

        if token:
            # 1. External app auth (taskhub / Expo) via HMAC signed token
            verified_username = verify_wschat_token(token, self.room_name)
            if not verified_username:
                await self.close(code=4001)
                return
            self.username = verified_username
        else:
            # 2. Native wschat browser session auth
            user = self.scope.get('user')
            if not user or not user.is_authenticated:
                await self.close(code=4001)
                return

            if self.room_name.startswith('dm_'):
                parts = self.room_name.split('_')
                if (
                    len(parts) != 3
                    or not parts[1].isdigit()
                    or not parts[2].isdigit()
                    or int(parts[1]) >= int(parts[2])
                    or user.id not in {int(parts[1]), int(parts[2])}
                ):
                    await self.close(code=4003)
                    return

            self.username = user.username

        self.room_group_name = f'chat_{self.room_name}'
        self.user_group_name = f'user_{self.username}'

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.channel_layer.group_add(self.user_group_name, self.channel_name)
        await self.accept()


        # Add user to room's active tracker
        room_users = ONLINE_USERS.setdefault(self.room_group_name, {})
        room_users[self.channel_name] = self.username

        # Send saved chat history only to the user who just joined
        history = await self.get_recent_messages()
        await self.send(text_data=json.dumps({
            'type': 'history',
            'messages': history,
        }))

        # Notify everyone that this user joined & broadcast updated online list
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'system_message',
                'message': f'{self.username} joined the room.',
            }
        )
        await self.broadcast_user_list()

    async def disconnect(self, close_code):
        if not hasattr(self, 'room_group_name'):
            return

        room_users = ONLINE_USERS.get(self.room_group_name)
        if room_users and self.channel_name in room_users:
            del room_users[self.channel_name]
            if not room_users:
                ONLINE_USERS.pop(self.room_group_name, None)

        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)
        await self.channel_layer.group_discard(self.user_group_name, self.channel_name)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'system_message',
                'message': f'{self.username} left the room.',
            }
        )
        await self.broadcast_user_list()

    async def receive(self, text_data):
        data = json.loads(text_data)
        msg_type = data.get('type', 'chat')
        username = self.username

        if msg_type == 'typing':
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'user_typing',
                    'username': username,
                    'is_typing': bool(data.get('is_typing', False)),
                    'sender_channel': self.channel_name,
                }
            )
            return

        message = data.get('message', '').strip()
        if not message:
            return

        timestamp_iso = await self.save_message(username, message)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'username': username,
                'message': message,
                'timestamp': timestamp_iso,
            }
        )
        if self.room_name.startswith('dm_'):
            recipient = data.get('recipient')  # passed from frontend when in a DM
            if recipient and recipient != username:
                await self.channel_layer.group_send(
                    f'user_{recipient}',
                    {
                        'type': 'unread_dm',
                        'sender': username,
                        'room_name': self.room_name,
                    }
                )


    async def broadcast_user_list(self):
        room_users = ONLINE_USERS.get(self.room_group_name, {})
        unique_users = sorted(set(room_users.values()), key=str.lower)
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'user_list_update',
                'users': unique_users,
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'chat',
            'username': event['username'],
            'message': event['message'],
            'timestamp': event['timestamp'],
        }))

    async def system_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'system',
            'message': event['message'],
        }))

    async def user_list_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'user_list',
            'users': event['users'],
        }))

    async def user_typing(self, event):
        if event.get('sender_channel') == self.channel_name:
            return
        await self.send(text_data=json.dumps({
            'type': 'typing',
            'username': event['username'],
            'is_typing': event['is_typing'],
        }))

    async def unread_dm(self, event):
        await self.send(text_data=json.dumps({
            'type': 'unread_dm',
            'sender': event['sender'],
            'room_name': event['room_name'],
        }))


    @database_sync_to_async
    def save_message(self, username, content):
        msg = Message.objects.create(
            room_name=self.room_name,
            username=username,
            content=content,
        )
        return msg.timestamp.isoformat()

    @database_sync_to_async
    def get_recent_messages(self):
        qs = Message.objects.filter(room_name=self.room_name).order_by('-timestamp')[:50]
        return [
            {
                'username': m.username,
                'message': m.content,
                'timestamp': m.timestamp.isoformat(),
            }
            for m in reversed(qs)
        ]
