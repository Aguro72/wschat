import json
from urllib.parse import parse_qs
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from .models import Message


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_name = self.scope['url_route']['kwargs']['room_name']
        self.room_group_name = f'chat_{self.room_name}'

        query_params = parse_qs(self.scope['query_string'].decode())
        self.username = query_params.get('username', ['Anonymous'])[0].strip() or 'Anonymous'

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

        # Send saved chat history only to the user who just joined
        history = await self.get_recent_messages()
        await self.send(text_data=json.dumps({
            'type': 'history',
            'messages': history,
        }))

        # Notify everyone in the room that this user joined
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'system_message',
                'message': f'{self.username} joined the room.',
            }
        )

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'system_message',
                'message': f'{self.username} left the room.',
            }
        )

    async def receive(self, text_data):
        data = json.loads(text_data)
        message = data.get('message', '').strip()
        username = data.get('username', self.username).strip() or self.username

        if not message:
            return

        await self.save_message(username, message)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'username': username,
                'message': message,
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'chat',
            'username': event['username'],
            'message': event['message'],
        }))

    async def system_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'system',
            'message': event['message'],
        }))

    @database_sync_to_async
    def save_message(self, username, content):
        Message.objects.create(
            room_name=self.room_name,
            username=username,
            content=content,
        )

    @database_sync_to_async
    def get_recent_messages(self):
        qs = Message.objects.filter(room_name=self.room_name).order_by('-timestamp')[:50]
        return [
            {'username': m.username, 'message': m.content}
            for m in reversed(qs)
        ]
