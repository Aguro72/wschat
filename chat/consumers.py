import json
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from .models import Message

# Tracks connected users per room: { 'chat_lobby': { 'channel_1': 'Dustin', ... } }
ONLINE_USERS = {}


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return
            
        self.username = user.username
        self.room_name = self.scope['url_route']['kwargs']['room_name']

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

        self.room_group_name = f'chat_{self.room_name}'

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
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
        # Always trust the authenticated session user, never client payload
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
