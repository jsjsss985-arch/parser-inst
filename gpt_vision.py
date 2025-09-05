import openai
from config import OPENAI_API_KEY
import tempfile
import requests
import os
import base64
import asyncio

openai.api_key = OPENAI_API_KEY

async def send_progress_message(message, current, total, action="скачано"):
    """Отправляет сообщение о прогрессе"""
    try:
        progress_text = f"📥 {action.capitalize()} {current}/{total} фотографий"
        await message.answer(progress_text)
    except Exception as e:
        print(f"Ошибка отправки прогресса: {e}")

def translate_images_with_gpt(image_urls, target_lang='ru', message=None):
    """Анализирует изображения, скачивая их и отправляя как base64"""
    
    if not image_urls:
        return "⚠️ Изображения недоступны для анализа."
    
    total_images = len(image_urls)
    print(f"🔍 Анализирую {total_images} изображений для поста")
    
    # Сохраняем порядок изображений
    print(f"📋 Порядок изображений: {[f'IMG_{i+1}' for i in range(total_images)]}")
    print(f"🔍 Начинаю анализ {total_images} изображений с сохранением порядка...")
    
    # Создаем список для хранения результатов в правильном порядке
    all_analyses = [None] * total_images
    successful_downloads = 0
    
    try:
        for idx, url in enumerate(image_urls, 1):
            try:
                print(f"📥 Скачиваю изображение {idx}/{total_images}: {url}")
                
                # Скачиваем изображение с повторными попытками
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
                }
                
                # Попытки скачивания с таймаутом
                for attempt in range(3):
                    try:
                        response = requests.get(url, headers=headers, timeout=20)
                        response.raise_for_status()
                        break
                    except requests.exceptions.Timeout:
                        print(f"Таймаут при скачивании изображения {idx}, попытка {attempt + 1}/3")
                        if attempt == 2:
                            raise Exception("Превышено время ожидания при скачивании")
                        continue
                    except requests.exceptions.RequestException as e:
                        print(f"Ошибка сети при скачивании изображения {idx}: {e}")
                        if attempt == 2:
                            raise e
                        continue
                
                # Кодируем изображение в base64
                image_base64 = base64.b64encode(response.content).decode('utf-8')
                
                # Определяем MIME тип
                content_type = response.headers.get('content-type', 'image/jpeg')
                if 'jpeg' in content_type or 'jpg' in content_type:
                    mime_type = 'image/jpeg'
                elif 'png' in content_type:
                    mime_type = 'image/png'
                elif 'webp' in content_type:
                    mime_type = 'image/webp'
                else:
                    mime_type = 'image/jpeg'
                
                print(f"✅ Изображение {idx}/{total_images} успешно скачано и закодировано")
                
                # Анализируем каждое изображение отдельно
                messages = [
                    {"role": "system", "content": f"Ты эксперт по анализу текста на изображениях. Твоя задача - найти и перевести на {target_lang} весь текст, который написан на фотографии. Опиши только то, что написано на фото: надписи, подписи, текст на баннерах, этикетках, экранах и т.д. Не описывай общее содержание фото, только текст. Если текст на английском - переведи на русский."},
                    {"role": "user", "content": [
                        {"type": "text", "text": f"Фото {idx}: Найди и переведи на русский язык весь текст, который написан на этом изображении. Опиши только надписи, подписи и текст на фото."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{image_base64}"}}
                    ]}
                ]
                
                # Отправляем запрос в GPT для каждого изображения с таймаутом
                try:
                    response = openai.chat.completions.create(
                        model="gpt-4o",
                        messages=messages,
                        max_tokens=800,
                        timeout=30
                    )
                    
                    analysis = response.choices[0].message.content
                    
                    # Сохраняем результат в правильной позиции (idx-1, так как индексация с 1)
                    all_analyses[idx-1] = f"**ФОТО {idx}:**\n{analysis}"
                    successful_downloads += 1
                    
                    print(f"🎯 Изображение {idx}/{total_images} проанализировано")
                    print(f"✅ Обработано изображение {idx}/{total_images}")
                    
                except Exception as e:
                    print(f"❌ Ошибка анализа изображения {idx}/{total_images}: {e}")
                    all_analyses[idx-1] = f"**ФОТО {idx}:**\n⚠️ Не удалось проанализировать изображение: {str(e)}"
                    continue
                    
            except Exception as e:
                print(f"❌ Ошибка обработки изображения {idx}/{total_images}: {e}")
                all_analyses[idx-1] = f"**ФОТО {idx}:**\n⚠️ Не удалось скачать изображение: {str(e)}"
                continue
        
        if successful_downloads == 0:
            return "⚠️ Не удалось скачать ни одного изображения. Instagram блокирует внешний доступ к медиафайлам."
        
        # Формируем итоговый отчет
        summary = f"📸 **АНАЛИЗ ИЗОБРАЖЕНИЙ**\n\n"
        summary += f"✅ Успешно проанализировано: {successful_downloads}/{total_images} изображений\n\n"
        
        if successful_downloads == total_images:
            summary += "🎯 Все изображения успешно обработаны!\n\n"
        else:
            summary += f"⚠️ {total_images - successful_downloads} изображений не удалось обработать\n\n"
        
        # Добавляем детальный анализ каждого изображения в правильном порядке
        for i, analysis in enumerate(all_analyses):
            if analysis is not None:
                summary += f"{analysis}\n\n"
            else:
                # Если анализ не был выполнен, добавляем заглушку
                summary += f"**ФОТО {i+1}:**\n⚠️ Изображение не было обработано\n\n"
        
        return summary
        
    except Exception as e:
        error_msg = str(e)
        if 'invalid_image_url' in error_msg.lower():
            return "⚠️ Instagram блокирует анализ изображений. Это нормально - Instagram защищает контент от внешних запросов."
        elif '400' in error_msg:
            return "⚠️ Ошибка доступа к изображениям (код 400). Instagram ограничивает внешний доступ к медиафайлам."
        elif 'timeout' in error_msg.lower():
            return "⏰ Превышено время ожидания при скачивании изображений. Попробуйте еще раз."
        else:
            print(f"Ошибка Vision API: {e}")
            return f"⚠️ Ошибка анализа изображений: {str(e)}" 