import asyncio
import sys
import tempfile
import os
import requests

class Logger(object):
    def __init__(self, filename="logs.txt"):
        self.terminal = sys.stdout
        self.log = open(filename, "a", encoding="utf-8")
    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)
    def flush(self):
        self.terminal.flush()
        self.log.flush()

sys.stdout = Logger()

print("Бот запускается!")
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from config import TELEGRAM_TOKEN
from apify_client import run_scraper, get_post_images, get_similar_accounts
from gpt_vision import translate_images_with_gpt
from text_uniquifier import uniquify_text, analyze_content_for_recommendations

class Form(StatesGroup):
    waiting_for_criteria = State()
    waiting_for_content_type = State()
    waiting_for_post_choice = State()
    waiting_for_action_choice = State()

# Хранилище данных пользователей
user_data = {}

bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

async def send_long_message(message: Message, text: str, max_length: int = 4000):
    """Отправляет длинное сообщение, разбивая его на части"""
    if len(text) <= max_length:
        await message.answer(text)
        return
    
    # Проверяем, является ли это анализом изображений
    is_image_analysis = "**ФОТО" in text and "АНАЛИЗ ИЗОБРАЖЕНИЙ" in text
    
    if is_image_analysis:
        # Для анализа изображений разбиваем по фотографиям
        parts = []
        current_part = ""
        lines = text.split('\n')
        
        for line in lines:
            # Если это начало новой фотографии и текущая часть уже содержит данные
            if line.startswith("**ФОТО") and current_part and len(current_part) > 1000:
                parts.append(current_part.strip())
                current_part = line + '\n'
            else:
                if len(current_part) + len(line) + 1 <= max_length:
                    current_part += line + '\n'
                else:
                    if current_part:
                        parts.append(current_part.strip())
                    current_part = line + '\n'
        
        if current_part:
            parts.append(current_part.strip())
    else:
        # Обычное разбиение для других сообщений
        parts = []
        current_part = ""
        
        for line in text.split('\n'):
            if len(current_part) + len(line) + 1 <= max_length:
                current_part += line + '\n'
            else:
                if current_part:
                    parts.append(current_part.strip())
                current_part = line + '\n'
        
        if current_part:
            parts.append(current_part.strip())
    
    # Отправляем части с нумерацией
    for i, part in enumerate(parts, 1):
        if len(parts) > 1:
            if is_image_analysis:
                part_text = f"📄 Часть {i}/{len(parts)}\n\n{part}"
            else:
                part_text = f"📄 Часть {i}/{len(parts)}\n\n{part}"
        else:
            part_text = part
        
        try:
            await message.answer(part_text)
        except Exception as e:
            print(f"Ошибка отправки части {i}: {e}")
            # Пробуем отправить без форматирования
            await message.answer(f"Часть {i}/{len(parts)}: {part[:3000]}...")

def create_posts_list_keyboard(posts, current_page=0, posts_per_page=8):
    """Создает клавиатуру со списком постов"""
    keyboard = []
    
    # Вычисляем диапазон постов для текущей страницы
    start_idx = current_page * posts_per_page
    end_idx = start_idx + posts_per_page
    page_posts = posts[start_idx:end_idx]
    
    # Добавляем посты
    for i, post in enumerate(page_posts):
        post_idx = start_idx + i
        like_count = post.get('like_count', 0)
        post_code = post.get('code', '')
        post_url = f"https://instagram.com/p/{post_code}" if post_code else ""
        
        # Форматируем количество лайков для лучшей читаемости
        if like_count >= 1000000:
            likes_text = f"{like_count // 1000000}M"
        elif like_count >= 1000:
            likes_text = f"{like_count // 1000}K"
        else:
            likes_text = str(like_count)
        
        button_text = f"{post_idx + 1}. ❤️ {likes_text} | {post_url}"
        keyboard.append([InlineKeyboardButton(text=button_text, callback_data=f"post_{post_idx}")])
    
    # Добавляем навигацию
    nav_buttons = []
    if current_page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"page_{current_page - 1}"))
    
    if end_idx < len(posts):
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"page_{current_page + 1}"))
    
    if nav_buttons:
        keyboard.append(nav_buttons)
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def create_action_keyboard(post_idx, user_id=None):
    """Создает клавиатуру с действиями для поста"""
    keyboard = []
    
    # Кнопка анализа всегда доступна
    keyboard.append([InlineKeyboardButton(text="🔍 Анализ фотографий", callback_data=f"analyze_{post_idx}")])
    
    # Кнопка рекомендаций доступна только после анализа
    if user_id and user_id in user_data:
        processed_posts = user_data[user_id].get('processed_posts', {})
        post_processed = processed_posts.get(post_idx, {})
        
        print(f"Создаем клавиатуру для поста {post_idx}, user_id: {user_id}")
        print(f"Обработанные данные: {post_processed}")
        print(f"Анализ выполнен: {post_processed.get('analyzed', False)}")
        
        if post_processed.get('analyzed'):
            keyboard.append([InlineKeyboardButton(text="💡 Рекомендации", callback_data=f"recommend_{post_idx}")])
            print(f"Добавляем активную кнопку рекомендаций для поста {post_idx}")
        else:
            keyboard.append([InlineKeyboardButton(text="💡 Рекомендации (требуется анализ)", callback_data="disabled")])
            print(f"Добавляем неактивную кнопку рекомендаций для поста {post_idx}")
    else:
        keyboard.append([InlineKeyboardButton(text="💡 Рекомендации (требуется анализ)", callback_data="disabled")])
        print(f"Добавляем неактивную кнопку рекомендаций (нет user_id)")
    
    keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_posts")])
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    welcome_text = """
🤖 **Instagram bot carousel & reels**

Доступные команды:
• `/start` - Начать парсинг постов

Введите username Instagram для поиска постов:

Примеры:
• @username
• username  
• https://instagram.com/username

Бот автоматически очистит username от лишних символов.
"""
    await message.answer(welcome_text, parse_mode="Markdown")
    await state.set_state(Form.waiting_for_criteria)

@dp.message(Form.waiting_for_criteria)
async def handle_criteria(message: Message, state: FSMContext):
    try:
        criteria = message.text.strip()
        print("Вызов run_scraper с:", criteria)
        await message.answer("🔍 Ищу посты, подождите...")
        
        # Добавляем таймаут для предотвращения бесконечного ожидания
        try:
            # Запускаем run_scraper в отдельном потоке с таймаутом
            loop = asyncio.get_event_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(None, run_scraper, criteria),
                timeout=300  # 5 минут таймаут
            )
        except asyncio.TimeoutError:
            await message.answer('⏰ Превышено время ожидания (5 мин). Попробуйте еще раз или проверьте правильность username.')
            return
        except Exception as e:
            await message.answer(f'❌ Ошибка при получении данных: {str(e)}')
            return
        
        print("Результат run_scraper:", result)
        
        if not result:
            await message.answer('❌ Ошибка: Не удалось получить ответ от API.')
            return
            
        if 'error' in result:
            error_msg = result['error']
            if '451' in error_msg:
                await message.answer('❌ Ошибка 451: API недоступен из вашего региона. Попробуйте использовать VPN.')
            elif 'Посты не найдены' in error_msg:
                await message.answer('❌ Посты не найдены. Возможные причины:\n• Аккаунт приватный\n• Неправильный username\n• Аккаунт заблокирован\n• API недоступен')
            elif 'Таймаут' in error_msg:
                await message.answer('⏰ Превышено время ожидания API. Попробуйте еще раз.')
            else:
                await message.answer(f'❌ Ошибка при получении постов: {error_msg}')
            return
            
        seconds_left = result.get('seconds_left', 0)
        if seconds_left > 0:
            mins = seconds_left // 60
            secs = seconds_left % 60
            await message.answer(f'Данные были получены недавно. Следующий запрос будет доступен через {mins} мин {secs} сек.')

        posts_list = result.get('posts', [])
        if not isinstance(posts_list, list):
            await message.answer('❌ Ошибка: Неверный формат ответа от API.')
            return
            
        if not posts_list:
            await message.answer('❌ Посты не найдены. Возможные причины:\n• Аккаунт приватный\n• Неправильный username\n• Аккаунт заблокирован\n• API недоступен')
            return

        # Убираем повторные посты и сортируем по лайкам
        unique_posts = []
        seen_codes = set()
        
        for post in posts_list:
            post_code = post.get('code', '')
            if post_code and post_code not in seen_codes:
                seen_codes.add(post_code)
                unique_posts.append(post)
        
        # Сортируем по количеству лайков (от большего к меньшему)
        sorted_posts = sorted(unique_posts, key=lambda x: x.get('like_count', 0), reverse=True)
        
        # Сохраняем все данные для пользователя
        user_data[message.from_user.id] = {
            'all_posts': sorted_posts,
            'posts': [],
            'reels': [],
            'current_page': 0,
            'processed_posts': {},  # Для хранения результатов обработки
            'username': criteria  # Сохраняем username для поиска похожих аккаунтов
        }
        
        # Разделяем посты и рилсы
        for post in sorted_posts:
            product_type = post.get('product_type', '')
            videos = post.get('videos', [])
            caption = post.get('caption', '').lower()
            
            # Рилсы имеют product_type 'clips' или содержат 'reel' в названии, или имеют видео
            is_reel = (product_type == 'clips' or 
                      'reel' in product_type.lower() or 
                      'reels' in product_type.lower() or
                      'reels' in caption or
                      'reel' in caption or
                      len(videos) > 0)
            
            # Дополнительная проверка: если это feed или carousel_container, то это точно пост
            is_post = (product_type == 'feed' or product_type == 'carousel_container')
            
            if is_reel:
                user_data[message.from_user.id]['reels'].append(post)
                print(f"Добавлен рилс: {post.get('code', '')} - {product_type}")
            elif is_post:
                user_data[message.from_user.id]['posts'].append(post)
                print(f"Добавлен пост: {post.get('code', '')} - {product_type}")
            else:
                # Если не определили точно, добавляем в посты по умолчанию
                user_data[message.from_user.id]['posts'].append(post)
                print(f"Добавлен пост (по умолчанию): {post.get('code', '')} - {product_type}")
        
        # Создаем клавиатуру выбора типа контента
        keyboard = [
            [InlineKeyboardButton(text="📸 Посты", callback_data="content_posts")],
            [InlineKeyboardButton(text="🎬 Рилсы", callback_data="content_reels")],
            [InlineKeyboardButton(text="👥 Похожие аккаунты", callback_data="content_similar")]
        ]
        
        posts_count = len(user_data[message.from_user.id]['posts'])
        reels_count = len(user_data[message.from_user.id]['reels'])
        
        print(f"Разделение контента: {len(sorted_posts)} всего, {posts_count} постов, {reels_count} рилсов")
        
        await message.answer(f'📋 Найдено контента:\n📸 Посты: {posts_count}\n🎬 Рилсы: {reels_count}\n👥 Похожие аккаунты: доступно\n\nВыберите тип контента для обработки:', reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await state.set_state(Form.waiting_for_content_type)
        
    except Exception as e:
        import traceback
        print('Ошибка в handle_criteria:', e)
        print(traceback.format_exc())
        await message.answer(f'Ошибка при получении постов: {e}')

@dp.callback_query(Form.waiting_for_content_type)
async def handle_content_type_choice(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор типа контента (посты или рилсы)"""
    user_id = callback.from_user.id
    user_info = user_data.get(user_id)
    
    if not user_info:
        await callback.answer("Данные не найдены. Начните заново.")
        return
    
    if callback.data == "content_posts":
        # Выбраны посты
        posts = user_info['posts']
        if not posts:
            await callback.message.edit_text("❌ Посты не найдены.")
            return
        
        # Устанавливаем посты как активный контент
        user_data[user_id]['active_content'] = 'posts'
        user_data[user_id]['current_content'] = posts
        
        # Создаем клавиатуру со списком постов
        keyboard = create_posts_list_keyboard(posts, 0)
        total_pages = (len(posts) + 7) // 8  # 8 постов на страницу
        
        # Подсчитываем общее количество лайков
        total_likes = sum(post.get('like_count', 0) for post in posts)
        if total_likes >= 1000000:
            likes_text = f"{total_likes // 1000000}M"
        elif total_likes >= 1000:
            likes_text = f"{total_likes // 1000}K"
        else:
            likes_text = str(total_likes)
        
        await callback.message.edit_text(f'📸 Посты ({len(posts)} шт, ❤️ {likes_text}) - страница 1/{total_pages}', reply_markup=keyboard)
        await state.set_state(Form.waiting_for_post_choice)
        
    elif callback.data == "content_reels":
        # Выбраны рилсы
        reels = user_info['reels']
        if not reels:
            await callback.message.edit_text("❌ Рилсы не найдены.")
            return
        
        # Устанавливаем рилсы как активный контент
        user_data[user_id]['active_content'] = 'reels'
        user_data[user_id]['current_content'] = reels
        
        # Создаем клавиатуру со списком рилсов
        keyboard = create_posts_list_keyboard(reels, 0)
        total_pages = (len(reels) + 7) // 8  # 8 рилсов на страницу
        
        # Подсчитываем общее количество лайков
        total_likes = sum(reel.get('like_count', 0) for reel in reels)
        if total_likes >= 1000000:
            likes_text = f"{total_likes // 1000000}M"
        elif total_likes >= 1000:
            likes_text = f"{total_likes // 1000}K"
        else:
            likes_text = str(total_likes)
        
        await callback.message.edit_text(f'🎬 Рилсы ({len(reels)} шт, ❤️ {likes_text}) - страница 1/{total_pages}', reply_markup=keyboard)
        await state.set_state(Form.waiting_for_post_choice)
        
    elif callback.data == "back_to_posts":
        # Возврат к выбору типа контента (посты или рилсы)
        posts = user_info['posts']
        reels = user_info['reels']
        
        # Создаем клавиатуру выбора типа контента
        keyboard = [
            [InlineKeyboardButton(text="📸 Посты", callback_data="content_posts")],
            [InlineKeyboardButton(text="🎬 Рилсы", callback_data="content_reels")],
            [InlineKeyboardButton(text="👥 Похожие аккаунты", callback_data="content_similar")]
        ]
        
        posts_count = len(posts)
        reels_count = len(reels)
        
        await callback.message.edit_text(f'📋 Найдено контента:\n📸 Посты: {posts_count}\n🎬 Рилсы: {reels_count}\n👥 Похожие аккаунты: доступно\n\nВыберите тип контента для обработки:', reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await state.set_state(Form.waiting_for_content_type)
        
    elif callback.data == "content_similar":
        # Выбраны похожие аккаунты
        username = user_info.get('username', '')
        if not username:
            await callback.message.edit_text("❌ Username не найден. Начните заново.")
            return
        
        await callback.message.edit_text("🔍 Ищу похожие аккаунты...")
        
        try:
            # Получаем похожие аккаунты через Apify
            print(f"🔍 Начинаю поиск похожих аккаунтов для: {username}")
            similar_result = get_similar_accounts(username)
            print(f"✅ Результат получен: {len(similar_result.get('related_profiles', []))} аккаунтов")
            
            if 'error' in similar_result:
                await callback.message.edit_text(f"❌ Ошибка при поиске похожих аккаунтов:\n\n{similar_result['error']}")
                keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_posts")]])
                await callback.message.edit_text("❌ Ошибка при поиске похожих аккаунтов", reply_markup=keyboard)
                await state.set_state(Form.waiting_for_action_choice)
                return
            
            # Формируем ответ
            original_profile = similar_result.get('original_profile', {})
            related_profiles = similar_result.get('related_profiles', [])
            
            print(f"📊 Формирую ответ: {len(related_profiles)} похожих аккаунтов")
            
            # Очищаем username для отображения
            clean_display_username = username
            if username.startswith('https://www.instagram.com/'):
                clean_display_username = username.replace('https://www.instagram.com/', '').replace('/', '')
            elif username.startswith('https://instagram.com/'):
                clean_display_username = username.replace('https://instagram.com/', '').replace('/', '')
            elif username.startswith('@'):
                clean_display_username = username[1:]
            
            response_text = f"✅ Профиль найден: @{clean_display_username}\n\n"
            
            if original_profile:
                response_text += f"👤 Имя: {original_profile.get('full_name', 'N/A')}\n"
                response_text += f"👥 Подписчики: {original_profile.get('follower_count', 0):,}\n"
                response_text += f"📈 Подписки: {original_profile.get('following_count', 0):,}\n"
                if original_profile.get('posts_count', 0) > 0:
                    response_text += f"📸 Постов: {original_profile.get('posts_count', 0):,}\n"
                if original_profile.get('highlight_reel_count', 0) > 0:
                    response_text += f"🎬 Highlight reels: {original_profile.get('highlight_reel_count', 0)}\n"
                if original_profile.get('igtv_video_count', 0) > 0:
                    response_text += f"📺 IGTV видео: {original_profile.get('igtv_video_count', 0)}\n"
                if original_profile.get('biography'):
                    bio = original_profile.get('biography', '')[:100]
                    response_text += f"📝 Биография: {bio}{'...' if len(original_profile.get('biography', '')) > 100 else ''}\n"
                if original_profile.get('external_url'):
                    response_text += f"🔗 Ссылка: {original_profile.get('external_url')}\n"
                if original_profile.get('business_category_name'):
                    response_text += f"🏢 Категория: {original_profile.get('business_category_name')}\n"
                verified = "✅" if original_profile.get('is_verified', False) else ""
                private = "🔒" if original_profile.get('is_private', False) else ""
                business = "🏢" if original_profile.get('is_business_account', False) else ""
                response_text += f"✨ Статус: {verified}{private}{business}\n"
            
            response_text += f"\n🔍 Найдено похожих аккаунтов: {len(related_profiles)}\n"
            
            # Добавляем статистику по типам аккаунтов
            reels_count = sum(1 for p in related_profiles if any(word in p.get('full_name', '').lower() for word in ['reels', 'рилс', 'видео', 'video']))
            producer_count = sum(1 for p in related_profiles if any(word in p.get('full_name', '').lower() for word in ['продюсер', 'producer', 'контент', 'content']))
            marketing_count = sum(1 for p in related_profiles if any(word in p.get('full_name', '').lower() for word in ['маркетинг', 'marketing', 'продажи', 'sales']))
            ai_count = sum(1 for p in related_profiles if any(word in p.get('full_name', '').lower() for word in ['ai', 'ии', 'нейросети', 'neural']))
            
            if reels_count > 0 or producer_count > 0 or marketing_count > 0 or ai_count > 0:
                response_text += f"📊 Статистика: 🎬 {reels_count} | 🎯 {producer_count} | 💰 {marketing_count} | 🤖 {ai_count}\n\n"
            
            # Определяем количество аккаунтов на страницу
            accounts_per_page = 15
            
            if related_profiles:
                # Показываем первые 15 аккаунтов (увеличиваем лимит)
                total_pages = (len(related_profiles) + accounts_per_page - 1) // accounts_per_page
                
                response_text += f"📋 Похожие аккаунты:\n\n"
                for i, profile in enumerate(related_profiles[:accounts_per_page], 1):
                    username_similar = profile.get('username', 'N/A')
                    full_name = profile.get('full_name', 'N/A')
                    verified = "✅" if profile.get('is_verified', False) else ""
                    private = "🔒" if profile.get('is_private', False) else ""
                    
                    # Добавляем эмодзи в зависимости от типа контента в имени
                    content_emoji = ""
                    if any(word in full_name.lower() for word in ['reels', 'рилс', 'видео', 'video']):
                        content_emoji = "🎬"
                    elif any(word in full_name.lower() for word in ['продюсер', 'producer', 'контент', 'content']):
                        content_emoji = "🎯"
                    elif any(word in full_name.lower() for word in ['маркетинг', 'marketing', 'продажи', 'sales']):
                        content_emoji = "💰"
                    elif any(word in full_name.lower() for word in ['ai', 'ии', 'нейросети', 'neural']):
                        content_emoji = "🤖"
                    else:
                        content_emoji = "👤"
                    
                    # Создаем ссылку на профиль
                    profile_url = f"https://instagram.com/{username_similar}"
                    response_text += f"  {i}. {content_emoji} {profile_url} {verified}{private}\n     {full_name}\n"
                
                if len(related_profiles) > accounts_per_page:
                    response_text += f"\n... и еще {len(related_profiles) - accounts_per_page} аккаунтов"
            else:
                response_text += "⚠️ Похожих аккаунтов не найдено"
            
            # Сохраняем результат в файл
            import json
            import re
            
            # Очищаем username для использования в имени файла
            clean_username = re.sub(r'[^\w\-_.]', '', username)
            if not clean_username:
                clean_username = "unknown_user"
            
            # Создаем более читаемое имя файла
            display_username = clean_display_username.replace('@', '')
            filename = f"similar_accounts_{display_username}.json"
            
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(similar_result, f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"Ошибка при сохранении файла: {e}")
                # Продолжаем работу без сохранения файла
            
            # Создаем простую клавиатуру с кнопкой "Назад"
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_posts")]])
            
            print(f"📤 Отправляю сообщение длиной {len(response_text)} символов")
            
            # Очищаем текст от проблемных символов для Markdown
            import re
            
            # Заменяем проблемные символы
            clean_response_text = response_text.replace('*', '•').replace('_', '-').replace('`', "'")
            
            # Убираем двойные символы разметки
            clean_response_text = re.sub(r'\*\*(.*?)\*\*', r'**\1**', clean_response_text)
            clean_response_text = re.sub(r'__(.*?)__', r'__\1__', clean_response_text)
            
            try:
                await callback.message.edit_text(clean_response_text, reply_markup=keyboard, parse_mode="Markdown")
            except Exception as e:
                print(f"Ошибка с Markdown, пробуем без разметки: {e}")
                # Если не работает с Markdown, отправляем без разметки
                await callback.message.edit_text(clean_response_text, reply_markup=keyboard)
            
            # Если есть больше аккаунтов, отправляем их отдельным сообщением
            if len(related_profiles) > accounts_per_page:
                # Формируем полный список всех аккаунтов
                all_accounts_text = f"👥 Все похожие аккаунты ({len(related_profiles)}):\n\n"
                
                for i, profile in enumerate(related_profiles, 1):
                    username_similar = profile.get('username', 'N/A')
                    full_name = profile.get('full_name', 'N/A')
                    verified = "✅" if profile.get('is_verified', False) else ""
                    private = "🔒" if profile.get('is_private', False) else ""
                    
                    # Добавляем эмодзи в зависимости от типа контента в имени
                    content_emoji = ""
                    if any(word in full_name.lower() for word in ['reels', 'рилс', 'видео', 'video']):
                        content_emoji = "🎬"
                    elif any(word in full_name.lower() for word in ['продюсер', 'producer', 'контент', 'content']):
                        content_emoji = "🎯"
                    elif any(word in full_name.lower() for word in ['маркетинг', 'marketing', 'продажи', 'sales']):
                        content_emoji = "💰"
                    elif any(word in full_name.lower() for word in ['ai', 'ии', 'нейросети', 'neural']):
                        content_emoji = "🤖"
                    else:
                        content_emoji = "👤"
                    
                    # Создаем ссылку на профиль
                    profile_url = f"https://instagram.com/{username_similar}"
                    all_accounts_text += f"  {i}. {content_emoji} {profile_url} {verified}{private}\n     {full_name}\n\n"
                
                # Отправляем все аккаунты с разделением
                await send_long_message(callback.message, all_accounts_text)
                
                # Отправляем дополнительное сообщение с кнопкой "Назад" для удобства
                await callback.message.answer("⬅️ Нажмите кнопку ниже для возврата", reply_markup=keyboard)
            
            await state.set_state(Form.waiting_for_action_choice)
            
        except Exception as e:
            print(f"Ошибка при поиске похожих аккаунтов: {e}")
            import traceback
            print(traceback.format_exc())
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_posts")]])
            await callback.message.edit_text("❌ Ошибка при поиске похожих аккаунтов", reply_markup=keyboard)
            await state.set_state(Form.waiting_for_action_choice)

@dp.callback_query(Form.waiting_for_post_choice)
async def handle_post_choice(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    user_info = user_data.get(user_id)
    
    if not user_info:
        await callback.answer("Данные не найдены. Начните заново.")
        return
    
    if callback.data.startswith("page_"):
        # Навигация по страницам
        page = int(callback.data.split('_')[1])
        current_content = user_info.get('current_content', user_info['posts'])
        active_content_type = user_info.get('active_content', 'posts')
        user_data[user_id]['current_page'] = page
        
        keyboard = create_posts_list_keyboard(current_content, page)
        total_pages = (len(current_content) + 7) // 8
        
        content_name = "Посты" if active_content_type == 'posts' else "Рилсы"
        content_icon = "📸" if active_content_type == 'posts' else "🎬"
        
        # Подсчитываем общее количество лайков
        total_likes = sum(post.get('like_count', 0) for post in current_content)
        if total_likes >= 1000000:
            likes_text = f"{total_likes // 1000000}M"
        elif total_likes >= 1000:
            likes_text = f"{total_likes // 1000}K"
        else:
            likes_text = str(total_likes)
        
        await callback.message.edit_text(f'{content_icon} {content_name} ({len(current_content)} шт, ❤️ {likes_text}) - страница {page + 1}/{total_pages}', reply_markup=keyboard)
        
    elif callback.data.startswith("post_"):
        # Выбор поста/рилса
        post_idx = int(callback.data.split('_')[1])
        current_content = user_info.get('current_content', user_info['posts'])
        active_content_type = user_info.get('active_content', 'posts')
        
        if post_idx >= len(current_content):
            await callback.answer("Контент не найден.")
            return
        
        post = current_content[post_idx]
        like_count = post.get('like_count', 0)
        post_code = post.get('code', '')
        post_url = f"https://instagram.com/p/{post_code}" if post_code else ""
        
        # Показываем информацию о посте/рилсе
        content_type = "ПОСТ" if active_content_type == 'posts' else "РИЛС"
        content_icon = "📸" if active_content_type == 'posts' else "🎬"
        
        post_info = f"{content_icon} **{content_type} {post_idx + 1}**\n\n"
        post_info += f"🔗 Ссылка: {post_url}\n"
        post_info += f"❤️ Лайки: {like_count}\n"
        
        caption = post.get('caption', '')
        if caption:
            post_info += f"📝 Текст: {caption[:100]}{'...' if len(caption) > 100 else ''}\n"
        
        # Для рилсов показываем только кнопку "Назад"
        if active_content_type == 'reels':
            keyboard = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_posts")]])
            print(f"Показываем рилс {post_idx + 1}")
        else:
            # Для постов показываем все кнопки действий
            await state.update_data(selected_post_idx=post_idx)
            keyboard = create_action_keyboard(post_idx, user_id)
            print(f"Показываем пост {post_idx + 1} с кнопками действий")
        
        await callback.message.edit_text(post_info, reply_markup=keyboard)
        await state.set_state(Form.waiting_for_action_choice)
        
    elif callback.data == "disabled":
        # Кнопка недоступна
        await callback.answer("⚠️ Сначала необходимо выполнить анализ фотографий!")
        
    elif callback.data == "back_to_posts":
        # Возврат к выбору типа контента (посты или рилсы)
        posts = user_info['posts']
        reels = user_info['reels']
        
        # Создаем клавиатуру выбора типа контента
        keyboard = [
            [InlineKeyboardButton(text="📸 Посты", callback_data="content_posts")],
            [InlineKeyboardButton(text="🎬 Рилсы", callback_data="content_reels")],
            [InlineKeyboardButton(text="👥 Похожие аккаунты", callback_data="content_similar")]
        ]
        
        posts_count = len(posts)
        reels_count = len(reels)
        
        await callback.message.edit_text(f'📋 Найдено контента:\n📸 Посты: {posts_count}\n🎬 Рилсы: {reels_count}\n👥 Похожие аккаунты: доступно\n\nВыберите тип контента для обработки:', reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await state.set_state(Form.waiting_for_content_type)

@dp.callback_query(Form.waiting_for_action_choice)
async def handle_action_choice(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    user_info = user_data.get(user_id)
    
    if not user_info:
        await callback.answer("Данные не найдены. Начните заново.")
        return
    
    data = await state.get_data()
    post_idx = data.get('selected_post_idx')
    current_content = user_info.get('current_content', user_info['posts'])
    active_content_type = user_info.get('active_content', 'posts')
    
    # Если это кнопка "Назад", обрабатываем её отдельно
    if callback.data == "back_to_posts":
        print("Обрабатываем кнопку 'Назад'")
        # Возврат к выбору типа контента (посты или рилсы)
        posts = user_info['posts']
        reels = user_info['reels']
        
        # Создаем клавиатуру выбора типа контента
        keyboard = [
            [InlineKeyboardButton(text="📸 Посты", callback_data="content_posts")],
            [InlineKeyboardButton(text="🎬 Рилсы", callback_data="content_reels")],
            [InlineKeyboardButton(text="👥 Похожие аккаунты", callback_data="content_similar")]
        ]
        
        posts_count = len(posts)
        reels_count = len(reels)
        
        await callback.message.edit_text(f'📋 Найдено контента:\n📸 Посты: {posts_count}\n🎬 Рилсы: {reels_count}\n👥 Похожие аккаунты: доступно\n\nВыберите тип контента для обработки:', reply_markup=InlineKeyboardMarkup(inline_keyboard=keyboard))
        await state.set_state(Form.waiting_for_content_type)
        return
    
    # Для других действий проверяем наличие post_idx
    if post_idx is None or post_idx >= len(current_content):
        await callback.answer("Контент не найден.")
        return
    
    post = current_content[post_idx]
    images = post.get('images', [])
    videos = post.get('videos', [])
    caption = post.get('caption', '')
    
    # Подготавливаем статистику поста
    post_stats = {
        'like_count': post.get('like_count', 0),
        'comment_count': post.get('comment_count', 0),
        'view_count': post.get('view_count', 0),
        'engagement_rate': post.get('engagement_rate', 0),
        'follower_count': post.get('follower_count', 0),
        'product_type': post.get('product_type', '')
    }
    
    if callback.data.startswith("analyze_"):
        # Анализ фотографий
        await callback.message.edit_text("🔍 Анализирую фотографии...")
        
        try:
            if images:
                valid_images = [url for url in images if isinstance(url, str) and url.startswith('http')]
                if valid_images:
                    # Убираем дубликаты, сохраняя порядок
                    unique_images = []
                    seen_urls = set()
                    for url in valid_images:
                        if url not in seen_urls:
                            unique_images.append(url)
                            seen_urls.add(url)
                    
                    print(f"🔍 Исходных изображений: {len(valid_images)}")
                    print(f"🔍 Уникальных изображений после дедупликации: {len(unique_images)}")
                    
                    # Логируем порядок изображений для отладки
                    print(f"🔍 Передаем {len(unique_images)} изображений в правильном порядке:")
                    for i, img_url in enumerate(unique_images, 1):
                        print(f"  {i}. {img_url[:50]}...")
                    
                    vision_result = translate_images_with_gpt(unique_images, message=callback.message)
                    await send_long_message(callback.message, vision_result)
                    
                    # Сохраняем результат анализа
                    if user_id not in user_data:
                        user_data[user_id] = {'posts': [], 'current_page': 0, 'processed_posts': {}}
                    if 'processed_posts' not in user_data[user_id]:
                        user_data[user_id]['processed_posts'] = {}
                    if post_idx not in user_data[user_id]['processed_posts']:
                        user_data[user_id]['processed_posts'][post_idx] = {}
                    
                    user_data[user_id]['processed_posts'][post_idx]['analyzed'] = True
                    user_data[user_id]['processed_posts'][post_idx]['vision_result'] = vision_result
                    user_data[user_id]['processed_posts'][post_idx]['original_caption'] = caption
                    
                    print(f"Сохранены данные анализа для поста {post_idx}:")
                    print(f"  analyzed: {user_data[user_id]['processed_posts'][post_idx]['analyzed']}")
                    print(f"  vision_result length: {len(vision_result)}")
                    print(f"  original_caption length: {len(caption)}")
                    
                    # Отправляем новое сообщение с меню
                    await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
                else:
                    await callback.message.edit_text("❌ Нет доступных изображений для анализа.")
                    await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
            else:
                await callback.message.edit_text("📸 В посте нет изображений для анализа.")
                await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
        except Exception as e:
            await callback.message.edit_text(f"❌ Ошибка при анализе: {e}")
            await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
        

        
    elif callback.data.startswith("recommend_"):
        # Рекомендации с уникализацией
        print(f"Обрабатываем кнопку рекомендаций для поста {post_idx}")
        await callback.message.edit_text("💡 Анализирую и составляю рекомендации...")
        
        try:
            # Проверяем, был ли выполнен анализ
            processed_data = user_info.get('processed_posts', {}).get(post_idx, {})
            
            if not processed_data.get('analyzed'):
                await callback.message.edit_text("❌ Сначала необходимо выполнить анализ фотографий.")
                await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
                return
            
            # Получаем результат анализа фотографий
            vision_result = processed_data.get('vision_result', '')
            if not vision_result:
                await callback.message.edit_text("❌ Результат анализа фотографий не найден.")
                await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
                return
            
            # Уникализируем текст с фотографий
            print(f"Уникализируем текст для рекомендаций длиной {len(vision_result)} символов")
            
            # Ограничиваем размер текста для уникализации
            text_to_uniquify = vision_result[:3000] if len(vision_result) > 3000 else vision_result
            
            uniquified_text = uniquify_text(text_to_uniquify)
            print(f"Результат уникализации: {len(uniquified_text)} символов")
            
            # Сохраняем результат уникализации
            if user_id not in user_data:
                user_data[user_id] = {'posts': [], 'current_page': 0, 'processed_posts': {}}
            if 'processed_posts' not in user_data[user_id]:
                user_data[user_id]['processed_posts'] = {}
            if post_idx not in user_data[user_id]['processed_posts']:
                user_data[user_id]['processed_posts'][post_idx] = {}
            
            user_data[user_id]['processed_posts'][post_idx]['uniquified'] = True
            user_data[user_id]['processed_posts'][post_idx]['uniquified_text'] = uniquified_text
            user_data[user_id]['processed_posts'][post_idx]['vision_result'] = vision_result
            
            # Составляем рекомендации на основе уникализированного текста
            recommendations = analyze_content_for_recommendations(
                processed_data.get('original_caption', caption),
                uniquified_text,
                post_stats
            )
            
            result_text = "🎯 **УНИКАЛИЗИРОВАННЫЙ ТЕКСТ С ФОТОГРАФИЙ:**\n\n" + uniquified_text + "\n\n" + "📊 **РЕКОМЕНДАЦИИ:**\n\n" + recommendations
            
            await send_long_message(callback.message, result_text)
            
        except Exception as e:
            await callback.message.edit_text(f"❌ Ошибка при обработке: {e}")
        
        # Возвращаемся к посту
        await show_post_actions_new_message(callback.message, post_idx, post, state, user_id)
    
    elif callback.data == "disabled":
        # Обработка неактивных кнопок
        await callback.answer("Сначала необходимо выполнить анализ фотографий!", show_alert=True)
    
    elif callback.data.startswith("similar_"):
        # Навигация по похожим аккаунтам
        user_id = callback.from_user.id
        user_info = user_data.get(user_id)
        
        if not user_info or 'similar_accounts' not in user_info:
            await callback.answer("Данные похожих аккаунтов не найдены.")
            return
        
        similar_accounts = user_info['similar_accounts']
        current_page = user_info.get('similar_accounts_page', 0)
        accounts_per_page = 10
        total_pages = (len(similar_accounts) + accounts_per_page - 1) // accounts_per_page
        
        if callback.data == "similar_prev":
            if current_page > 0:
                user_data[user_id]['similar_accounts_page'] = current_page - 1
                current_page -= 1
        elif callback.data == "similar_next":
            if current_page < total_pages - 1:
                user_data[user_id]['similar_accounts_page'] = current_page + 1
                current_page += 1
        elif callback.data == "similar_page":
            # Просто показываем текущую страницу
            pass
        
        # Показываем аккаунты для текущей страницы
        start_idx = current_page * accounts_per_page
        end_idx = min(start_idx + accounts_per_page, len(similar_accounts))
        page_accounts = similar_accounts[start_idx:end_idx]
        
        # Формируем текст с аккаунтами текущей страницы
        response_text = f"👥 **Похожие аккаунты (страница {current_page + 1}/{total_pages}):**\n\n"
        
        for i, profile in enumerate(page_accounts, start_idx + 1):
            username_similar = profile.get('username', 'N/A')
            full_name = profile.get('full_name', 'N/A')
            verified = "✅" if profile.get('is_verified', False) else ""
            private = "🔒" if profile.get('is_private', False) else ""
            response_text += f"  {i}. @{username_similar} {verified}{private}\n     {full_name}\n\n"
        
        # Создаем клавиатуру с кнопками навигации
        keyboard_buttons = []
        
        if total_pages > 1:
            nav_row = []
            if current_page > 0:
                nav_row.append(InlineKeyboardButton(text="◀️", callback_data="similar_prev"))
            nav_row.append(InlineKeyboardButton(text=f"{current_page + 1}/{total_pages}", callback_data="similar_page"))
            if current_page < total_pages - 1:
                nav_row.append(InlineKeyboardButton(text="▶️", callback_data="similar_next"))
            keyboard_buttons.append(nav_row)
        
        # Кнопка "Назад"
        keyboard_buttons.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_posts")])
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
        
        await callback.message.edit_text(response_text, reply_markup=keyboard, parse_mode="Markdown")

async def show_post_actions(message: Message, post_idx: int, post: dict, state: FSMContext):
    """Показывает действия для поста после обработки"""
    user_id = message.from_user.id
    user_info = user_data.get(user_id, {})
    active_content_type = user_info.get('active_content', 'posts')
    
    like_count = post.get('like_count', 0)
    post_code = post.get('code', '')
    post_url = f"https://instagram.com/p/{post_code}" if post_code else ""
    
    content_type = "ПОСТ" if active_content_type == 'posts' else "РИЛС"
    content_icon = "📸" if active_content_type == 'posts' else "🎬"
    
    post_info = f"{content_icon} **{content_type} {post_idx + 1}**\n\n"
    post_info += f"🔗 Ссылка: {post_url}\n"
    post_info += f"❤️ Лайки: {like_count}\n"
    
    caption = post.get('caption', '')
    if caption:
        post_info += f"📝 Текст: {caption[:100]}{'...' if len(caption) > 100 else ''}\n"
    
    keyboard = create_action_keyboard(post_idx, user_id)
    await message.edit_text(post_info, reply_markup=keyboard)
    await state.set_state(Form.waiting_for_action_choice)

async def show_post_actions_new_message(message: Message, post_idx: int, post: dict, state: FSMContext, user_id=None):
    """Отправляет новое сообщение с действиями для поста"""
    if user_id is None:
        user_id = message.from_user.id
    user_info = user_data.get(user_id, {})
    active_content_type = user_info.get('active_content', 'posts')
    
    like_count = post.get('like_count', 0)
    post_code = post.get('code', '')
    post_url = f"https://instagram.com/p/{post_code}" if post_code else ""
    
    content_type = "ПОСТ" if active_content_type == 'posts' else "РИЛС"
    content_icon = "📸" if active_content_type == 'posts' else "🎬"
    
    post_info = f"{content_icon} **{content_type} {post_idx + 1}**\n\n"
    post_info += f"🔗 Ссылка: {post_url}\n"
    post_info += f"❤️ Лайки: {like_count}\n"
    
    caption = post.get('caption', '')
    if caption:
        post_info += f"📝 Текст: {caption[:100]}{'...' if len(caption) > 100 else ''}\n"
    
    keyboard = create_action_keyboard(post_idx, user_id)
    await message.answer(post_info, reply_markup=keyboard)
    await state.set_state(Form.waiting_for_action_choice)



if __name__ == "__main__":
    print("Старт polling...")
    try:
        asyncio.run(dp.start_polling(bot))
    except Exception as e:
        print(f"Ошибка запуска бота: {e}")
        import traceback
        print(traceback.format_exc()) 