#!/usr/bin/env python3
"""
Тестовый скрипт для проверки порядка обработки изображений
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from gpt_vision import translate_images_with_gpt

def test_image_order():
    """Тестирует порядок обработки изображений"""
    
    # Тестовые URL изображений (замените на реальные)
    test_images = [
        "https://example.com/image1.jpg",
        "https://example.com/image2.jpg", 
        "https://example.com/image3.jpg",
        "https://example.com/image4.jpg"
    ]
    
    print("🧪 Тестирую порядок обработки изображений...")
    print(f"📋 Количество изображений: {len(test_images)}")
    print("📋 Ожидаемый порядок:")
    for i, url in enumerate(test_images, 1):
        print(f"  {i}. {url}")
    
    print("\n" + "="*50)
    
    # Вызываем функцию анализа
    try:
        result = translate_images_with_gpt(test_images)
        print("\n✅ Результат анализа:")
        print(result)
    except Exception as e:
        print(f"❌ Ошибка при тестировании: {e}")
        import traceback
        print(traceback.format_exc())

if __name__ == "__main__":
    test_image_order() 