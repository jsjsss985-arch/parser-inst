import requests
from config import RAPIDAPI_KEY, APIFY_API_KEY
import urllib.parse
import time
import json

RAPIDAPI_BASE_URL = "https://instagram-scraper-stable-api.p.rapidapi.com"
APIFY_BASE_URL = "https://api.apify.com/v2"

HEADERS = {
    "X-RapidAPI-Key": RAPIDAPI_KEY,
    "X-RapidAPI-Host": "instagram-scraper-stable-api.p.rapidapi.com",
    "Content-Type": "application/x-www-form-urlencoded"
}

def get_apify_profile_data(username):
    """Получает данные профиля через Apify Instagram Profile Scraper"""
    try:
        # Очищаем username от лишних символов
        username = username.strip()
        if username.startswith('@'):
            username = username[1:]  # Убираем @
        if username.startswith('https://www.instagram.com/'):
            username = username.replace('https://www.instagram.com/', '').replace('/', '')
        if username.startswith('https://instagram.com/'):
            username = username.replace('https://instagram.com/', '').replace('/', '')
        
        print(f'🔍 Очищенный username для Apify: "{username}"')
        
        # Подготавливаем данные для Apify согласно документации
        input_data = {
            "usernames": [username],
            "resultsType": "details",  # Получаем детальную информацию
            "addParentData": False,    # Не добавляем данные родительского аккаунта
            "searchType": "user"       # Тип поиска - пользователь
        }
        
        # Запускаем актор синхронно с получением данных
        url = f"{APIFY_BASE_URL}/acts/apify~instagram-profile-scraper/run-sync-get-dataset-items"
        params = {
            "token": APIFY_API_KEY
        }
        
        print(f'📡 Отправляем запрос к Apify API...')
        response = requests.post(url, params=params, json=input_data, timeout=120)
        response.raise_for_status()
        
        result = response.json()
        print(f'✅ Apify ответ получен, количество профилей: {len(result) if isinstance(result, list) else "не список"}')
        
        if result and isinstance(result, list) and len(result) > 0:
            profile_data = result[0]
            print(f'👤 Профиль найден: {profile_data.get("username", "N/A")}')
            return profile_data
        else:
            print(f'❌ Профиль не найден или пустой ответ')
            return None
            
    except requests.exceptions.Timeout:
        print(f'⏰ Таймаут при запросе к Apify API')
        return None
    except requests.exceptions.RequestException as e:
        print(f'❌ Ошибка запроса к Apify API: {e}')
        return None
    except Exception as e:
        print(f'❌ Неожиданная ошибка при получении данных через Apify: {e}')
        return None

def get_similar_accounts(username):
    """Получает список похожих аккаунтов через Apify Instagram Profile Scraper"""
    try:
        print(f'🔍 Начинаю поиск похожих аккаунтов для: {username}')
        
        profile_data = get_apify_profile_data(username)
        
        if not profile_data:
            return {'error': f'Профиль {username} не найден или недоступен. Проверьте правильность username.'}
        
        # Получаем похожие аккаунты согласно документации Apify
        related_profiles = profile_data.get('relatedProfiles', [])
        print(f'👥 Найдено похожих аккаунтов: {len(related_profiles)}')
        
        # Форматируем результат
        formatted_accounts = []
        for i, account in enumerate(related_profiles):
            formatted_account = {
                'username': account.get('username', ''),
                'full_name': account.get('full_name', ''),
                'is_verified': account.get('is_verified', False),
                'is_private': account.get('is_private', False),
                'profile_pic_url': account.get('profile_pic_url', ''),
                'id': account.get('id', '')
            }
            formatted_accounts.append(formatted_account)
            print(f'  {i+1}. @{formatted_account["username"]} - {formatted_account["full_name"]}')
        
        # Формируем данные оригинального профиля согласно документации Apify
        original_profile = {
            'username': profile_data.get('username', ''),
            'full_name': profile_data.get('fullName', ''),
            'follower_count': profile_data.get('followersCount', 0),
            'following_count': profile_data.get('followsCount', 0),
            'biography': profile_data.get('biography', ''),
            'is_verified': profile_data.get('verified', False),
            'is_private': profile_data.get('private', False),
            'profile_pic_url': profile_data.get('profilePicUrl', ''),
            'profile_pic_url_hd': profile_data.get('profilePicUrlHD', ''),
            'external_url': profile_data.get('externalUrl', ''),
            'external_url_shimmed': profile_data.get('externalUrlShimmed', ''),
            'igtv_video_count': profile_data.get('igtvVideoCount', 0),
            'posts_count': profile_data.get('postsCount', 0),
            'highlight_reel_count': profile_data.get('highlightReelCount', 0),
            'is_business_account': profile_data.get('isBusinessAccount', False),
            'joined_recently': profile_data.get('joinedRecently', False),
            'business_category_name': profile_data.get('businessCategoryName', ''),
            'has_channel': profile_data.get('hasChannel', False),
            'facebook_page': profile_data.get('facebookPage', ''),
            'url': profile_data.get('url', ''),
            'id': profile_data.get('id', '')
        }
        
        print(f'✅ Поиск завершен успешно')
        
        return {
            'related_profiles': formatted_accounts,
            'total_count': len(formatted_accounts),
            'original_profile': original_profile
        }
        
    except Exception as e:
        print(f'❌ Ошибка получения похожих аккаунтов: {e}')
        import traceback
        print(traceback.format_exc())
        return {'error': f'Ошибка при поиске похожих аккаунтов: {str(e)}'}

def get_user_data(username):
    """Получает данные пользователя"""
    try:
        data = {
            "username_or_url": username,
            "data": "basic"
        }
        response = requests.post(f"{RAPIDAPI_BASE_URL}/ig_get_fb_profile.php", data=data, headers=HEADERS, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        print('Таймаут при получении данных пользователя')
        return None
    except Exception as e:
        print(f'Ошибка получения данных пользователя: {e}')
        return None

def get_post_data(post_url_or_code):
    """Получает данные конкретного поста"""
    try:
        encoded = urllib.parse.quote(post_url_or_code, safe='')
        url = f"{RAPIDAPI_BASE_URL}/get_media_data.php?reel_post_code_or_url={encoded}&type=post"
        response = requests.get(url, headers=HEADERS, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        print('Таймаут при получении данных поста')
        return None
    except Exception as e:
        print(f'Ошибка получения данных поста: {e}')
        return None

def run_scraper(username, amount=50):
    """Получает посты с пагинацией для большего количества постов"""
    # Очищаем username от лишних символов
    username = username.strip()
    if username.startswith('@'):
        username = username[1:]  # Убираем @
    if username.startswith('https://www.instagram.com/'):
        username = username.replace('https://www.instagram.com/', '').replace('/', '')
    if username.startswith('https://instagram.com/'):
        username = username.replace('https://instagram.com/', '').replace('/', '')
    
    print(f'Очищенный username: "{username}"')
    
    all_posts = []
    pagination_token = ""
    page_count = 0
    max_pages = 5  # Уменьшаем максимум страниц для предотвращения бесконечного цикла
    max_total_posts = 100  # Максимум постов для предотвращения бесконечного цикла
    
    # Получаем данные пользователя для статистики
    user_data = get_user_data(username)
    follower_count = 0
    if user_data and isinstance(user_data, dict):
        follower_count = user_data.get('follower_count', 0)
        print(f'Данные пользователя: {user_data}')
    
    try:
        start_time = time.time()
        max_execution_time = 120  # Максимум 2 минуты на выполнение
        
        while pagination_token is not None and page_count < max_pages and len(all_posts) < max_total_posts:
            # Проверяем, не превышено ли время выполнения
            if time.time() - start_time > max_execution_time:
                print(f'Превышено время выполнения ({max_execution_time} сек)')
                break
            # Пробуем разные варианты username
            username_variants = [
                username,  # Просто username
                f"https://www.instagram.com/{username}/",  # Полный URL
                f"@{username}",  # С @
            ]
            
            success = False
            for variant in username_variants:
                try:
                    # Кодируем username как URL
                    encoded_username = urllib.parse.quote(variant, safe='')
                    data = {
                        "username_or_url": encoded_username,
                        "amount": str(amount),
                        "pagination_token": pagination_token if pagination_token else ""
                    }
                    
                    print(f'Пробуем вариант username: "{variant}"')
                    print(f'Запрос страницы {page_count + 1}, токен: {pagination_token}')
                    print(f'Отправляемые данные: {data}')
                    
                    response = requests.post(f"{RAPIDAPI_BASE_URL}/get_ig_user_posts.php", data=data, headers=HEADERS, timeout=30)
                    print(f'HTTP статус: {response.status_code}')
                    print(f'Заголовки ответа: {dict(response.headers)}')
                    
                    response.raise_for_status()
                    result = response.json()
                    
                    print(f'RapidAPI ответ для страницы {page_count + 1}: {result}')
                    print(f'Тип ответа: {type(result)}')
                    
                    if isinstance(result, dict):
                        print(f'Ключи в ответе: {list(result.keys())}')
                        if 'posts' in result:
                            posts = result['posts']
                            print(f'Количество постов в ответе: {len(posts) if isinstance(posts, list) else "не список"}')
                            if isinstance(posts, list) and len(posts) > 0:
                                success = True
                                break  # Успешно, выходим из цикла вариантов
                            else:
                                print(f'Пустой список постов для варианта "{variant}"')
                                continue
                        elif 'error' in result:
                            error_msg = result["error"]
                            print(f'Ошибка API с вариантом "{variant}": {error_msg}')
                            if 'Invalid or missing username' in error_msg or 'user does not exist' in error_msg:
                                continue  # Пробуем следующий вариант
                            else:
                                return {'error': f'API Error: {error_msg}', 'seconds_left': 0}
                        else:
                            print(f'Неожиданная структура ответа: {result}')
                            continue
                    elif isinstance(result, list):
                        print(f'Получен список из {len(result)} элементов')
                        success = True
                        break
                    else:
                        print(f'Неожиданный тип ответа: {type(result)}')
                        
                except requests.exceptions.Timeout:
                    print(f'Таймаут с вариантом "{variant}"')
                    continue
                except Exception as e:
                    print(f'Ошибка с вариантом "{variant}": {e}')
                    continue
            
            if not success:
                print(f'Все варианты username не сработали для "{username}"')
                if page_count == 0:
                    return {'error': f'Пользователь "{username}" не найден. Проверьте правильность username.', 'seconds_left': 0}
                else:
                    print(f'Получено {len(all_posts)} постов, но дальнейшая пагинация не работает')
                    break
            
            if isinstance(result, dict) and 'posts' in result:
                page_posts = []
                posts = result['posts']
                if not isinstance(posts, list):
                    print(f'Поле posts не является списком: {type(posts)}')
                    break
                    
                for i, post_item in enumerate(posts):
                    print(f'Обрабатываю пост {i+1}: {post_item}')
                    node = post_item.get('node', {})
                    
                    # Извлекаем статистику
                    like_count = node.get('like_count', node.get('edge_liked_by', {}).get('count', 0))
                    comment_count = node.get('comment_count', node.get('edge_media_to_comment', {}).get('count', 0))
                    view_count = node.get('view_count', node.get('video_view_count', 0))
                    taken_at_timestamp = node.get('taken_at_timestamp', 0)
                    product_type = node.get('product_type', '')
                    
                    # Вычисляем engagement rate
                    engagement_rate = 0
                    if follower_count > 0:
                        engagement_rate = (like_count + comment_count) / follower_count
                    
                    post = {
                        'code': str(node.get('code', '')),
                        'caption': (node.get('caption', {}) or {}).get('text', '') if isinstance(node.get('caption'), dict) else (node.get('caption') or ''),
                        'images': [],
                        'videos': [],
                        'like_count': like_count,
                        'comment_count': comment_count,
                        'view_count': view_count,
                        'taken_at_timestamp': taken_at_timestamp,
                        'product_type': product_type,
                        'engagement_rate': round(engagement_rate * 100, 2),  # в процентах
                        'follower_count': follower_count
                    }
                    
                    # Обычные изображения
                    if 'image_versions2' in node and node['image_versions2']:
                        candidates = node['image_versions2'].get('candidates', [])
                        image_urls = [c.get('url') for c in candidates if isinstance(c, dict) and 'url' in c and isinstance(c['url'], str)]
                        # Берем только первое изображение для обычных постов (не карусель)
                        if not node.get('carousel_media'):
                            post['images'].extend(image_urls[:1])
                        else:
                            post['images'].extend(image_urls)
                    
                    # Видео
                    if 'video_versions' in node and node['video_versions']:
                        video_urls = [v.get('url') for v in node['video_versions'] if isinstance(v, dict) and 'url' in v and isinstance(v['url'], str)]
                        post['videos'].extend(video_urls)
                    
                    # Карусель
                    if 'carousel_media' in node and node['carousel_media']:
                        print(f"📸 Обрабатываем карусель с {len(node['carousel_media'])} элементами")
                        for i, media in enumerate(node['carousel_media']):
                            if not isinstance(media, dict):
                                continue
                            print(f"  📷 Элемент карусели {i+1}:")
                            # Картинки в карусели
                            if 'image_versions2' in media and media['image_versions2']:
                                candidates = media['image_versions2'].get('candidates', [])
                                image_urls = [c.get('url') for c in candidates if isinstance(c, dict) and 'url' in c and isinstance(c['url'], str)]
                                # Берем только первое изображение для каждого элемента карусели
                                if image_urls:
                                    post['images'].append(image_urls[0])
                                    print(f"    Добавлено 1 изображение из {len(image_urls)} доступных")
                            # Видео в карусели
                            if 'video_versions' in media and media['video_versions']:
                                video_urls = [v.get('url') for v in media['video_versions'] if isinstance(v, dict) and 'url' in v and isinstance(v['url'], str)]
                                if video_urls:
                                    post['videos'].append(video_urls[0])
                                    print(f"    Добавлено 1 видео из {len(video_urls)} доступных")
                    
                    # Гарантируем типы
                    post['images'] = [url for url in post['images'] if isinstance(url, str)]
                    post['videos'] = [url for url in post['videos'] if isinstance(url, str)]
                    post['caption'] = str(post['caption']) if post['caption'] is not None else ''
                    post['code'] = str(post['code']) if post['code'] is not None else ''
                    page_posts.append(post)
                    print(f'Добавлен пост: {post["code"]} с {len(post["images"])} изображениями и {len(post["videos"])} видео')
                    
                    # Логируем порядок изображений для отладки
                    if len(post['images']) > 0:
                        print(f"📋 Финальный порядок изображений для поста {post['code']}:")
                        for i, img_url in enumerate(post['images'], 1):
                            print(f"  {i}. {img_url[:50]}...")
                
                all_posts.extend(page_posts)
                
                # Получаем токен для следующей страницы
                pagination_token = result.get('pagination_token', None)
                if not pagination_token:
                    print('Токен пагинации пустой, завершаем')
                    break
                    
            elif isinstance(result, list):
                print(f'Получен список URL, обрабатываем {len(result)} элементов')
                for url in result:
                    if isinstance(url, str):
                        all_posts.append({
                            'code': '', 
                            'caption': '', 
                            'images': [url], 
                            'videos': [],
                            'like_count': 0,
                            'comment_count': 0,
                            'view_count': 0,
                            'taken_at_timestamp': 0,
                            'product_type': '',
                            'engagement_rate': 0,
                            'follower_count': follower_count
                        })
                break
            else:
                print(f'Неожиданный формат ответа для страницы {page_count + 1}: {result}')
                break
            
            page_count += 1
            
            # Небольшая пауза между запросами
            time.sleep(1)
        
        print(f'Всего получено постов: {len(all_posts)}')
        if len(all_posts) == 0:
            return {'error': 'Посты не найдены. Возможно, аккаунт приватный или недоступен.', 'seconds_left': 0}
        return {'posts': all_posts, 'seconds_left': 0, 'user_data': user_data}
        
    except Exception as e:
        print('Ошибка в run_scraper:', e)
        import traceback
        print(traceback.format_exc())
        return {'error': str(e), 'seconds_left': 0}

def get_post_images(post):
    # Возвращает список url изображений и видео из поста
    images = post.get('images', [])
    videos = post.get('videos', [])
    return images + videos 

def check_api_availability():
    """
    Проверяет доступность API и возвращает статус
    """
    try:
        # Простой тестовый запрос
        test_data = {
            "username_or_url": "instagram",
            "amount": "1",
            "pagination_token": ""
        }
        
        response = make_request_with_retry(f"{RAPIDAPI_BASE_URL}/get_ig_user_posts.php", data=test_data, headers=HEADERS, max_retries=1, base_delay=1)
        
        if response.status_code == 200:
            return True, "API доступен"
        elif response.status_code == 429:
            return False, "API ограничен (429 - Too Many Requests)"
        elif response.status_code == 403:
            return False, "API заблокирован (403 - Forbidden)"
        else:
            return False, f"API недоступен (HTTP {response.status_code})"
            
    except Exception as e:
        return False, f"Ошибка подключения к API: {str(e)}"

def get_fallback_user_info(username):
    """
    Альтернативный метод получения базовой информации о пользователе
    """
    try:
        # Пробуем получить данные через профиль
        profile_data = get_apify_profile_data(username)
        if profile_data:
            return {
                'username': profile_data.get('username', username),
                'full_name': profile_data.get('fullName', ''),
                'follower_count': profile_data.get('followersCount', 0),
                'following_count': profile_data.get('followsCount', 0),
                'biography': profile_data.get('biography', ''),
                'is_verified': profile_data.get('verified', False),
                'is_private': profile_data.get('private', False),
                'profile_pic_url': profile_data.get('profilePicUrl', ''),
                'posts_count': profile_data.get('postsCount', 0)
            }
    except Exception as e:
        print(f'Ошибка получения fallback данных: {e}')
    
    # Возвращаем минимальную информацию
    return {
        'username': username,
        'full_name': '',
        'follower_count': 0,
        'following_count': 0,
        'biography': '',
        'is_verified': False,
        'is_private': False,
        'profile_pic_url': '',
        'posts_count': 0
    } 