#!/usr/bin/env python3
"""
Hudson Integration Test - Test Telegram webhook and authentication flow
"""

import requests
import json
import time
from datetime import datetime

class HudsonIntegrationTester:
    def __init__(self):
        self.base_url = "https://hudson-assistant-1.preview.emergentagent.com"
        self.api_url = f"{self.base_url}/api"
        self.webhook_secret = "hudson_secure_webhook_2024"
        self.test_telegram_id = 987654321  # Test user ID
        
    def log(self, message: str, level: str = "INFO"):
        """Log test messages with timestamp"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] {level}: {message}")
    
    def test_telegram_webhook_message_processing(self):
        """Test sending a message through Telegram webhook"""
        self.log("🔍 Testing Telegram webhook message processing...")
        
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Simulate a Telegram update with a message
            telegram_update = {
                "update_id": 123456,
                "message": {
                    "message_id": 1,
                    "from": {
                        "id": self.test_telegram_id,
                        "is_bot": False,
                        "first_name": "Test",
                        "username": "testuser"
                    },
                    "chat": {
                        "id": self.test_telegram_id,
                        "first_name": "Test",
                        "username": "testuser",
                        "type": "private"
                    },
                    "date": int(time.time()),
                    "text": "Hello Hudson, can you help me?"
                }
            }
            
            response = requests.post(webhook_url, json=telegram_update)
            
            if response.status_code == 200:
                self.log("✅ Webhook processed message successfully")
                return True
            else:
                self.log(f"❌ Webhook failed with status: {response.status_code}")
                self.log(f"Response: {response.text}")
                return False
                
        except Exception as e:
            self.log(f"❌ Webhook test error: {str(e)}")
            return False
    
    def test_login_command_webhook(self):
        """Test /login command through webhook"""
        self.log("🔍 Testing /login command through webhook...")
        
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Simulate /login command
            telegram_update = {
                "update_id": 123457,
                "message": {
                    "message_id": 2,
                    "from": {
                        "id": self.test_telegram_id,
                        "is_bot": False,
                        "first_name": "Test",
                        "username": "testuser"
                    },
                    "chat": {
                        "id": self.test_telegram_id,
                        "first_name": "Test",
                        "username": "testuser",
                        "type": "private"
                    },
                    "date": int(time.time()),
                    "text": "/login"
                }
            }
            
            response = requests.post(webhook_url, json=telegram_update)
            
            if response.status_code == 200:
                self.log("✅ /login command processed successfully")
                return True
            else:
                self.log(f"❌ /login command failed with status: {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"❌ /login command test error: {str(e)}")
            return False
    
    def test_help_command_webhook(self):
        """Test /help command through webhook"""
        self.log("🔍 Testing /help command through webhook...")
        
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Simulate /help command
            telegram_update = {
                "update_id": 123458,
                "message": {
                    "message_id": 3,
                    "from": {
                        "id": self.test_telegram_id,
                        "is_bot": False,
                        "first_name": "Test",
                        "username": "testuser"
                    },
                    "chat": {
                        "id": self.test_telegram_id,
                        "first_name": "Test",
                        "username": "testuser",
                        "type": "private"
                    },
                    "date": int(time.time()),
                    "text": "/help"
                }
            }
            
            response = requests.post(webhook_url, json=telegram_update)
            
            if response.status_code == 200:
                self.log("✅ /help command processed successfully")
                return True
            else:
                self.log(f"❌ /help command failed with status: {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"❌ /help command test error: {str(e)}")
            return False
    
    def test_gemini_integration_via_webhook(self):
        """Test Gemini AI integration through webhook"""
        self.log("🔍 Testing Gemini AI integration via webhook...")
        
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Simulate a complex message that should trigger Gemini processing
            telegram_update = {
                "update_id": 123459,
                "message": {
                    "message_id": 4,
                    "from": {
                        "id": self.test_telegram_id,
                        "is_bot": False,
                        "first_name": "Test",
                        "username": "testuser"
                    },
                    "chat": {
                        "id": self.test_telegram_id,
                        "first_name": "Test",
                        "username": "testuser",
                        "type": "private"
                    },
                    "date": int(time.time()),
                    "text": "Remind me to call my dentist tomorrow at 2 PM"
                }
            }
            
            response = requests.post(webhook_url, json=telegram_update)
            
            if response.status_code == 200:
                self.log("✅ Gemini AI processing webhook successful")
                return True
            else:
                self.log(f"❌ Gemini AI processing failed with status: {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"❌ Gemini AI test error: {str(e)}")
            return False
    
    def run_integration_tests(self):
        """Run all integration tests"""
        self.log("🚀 Starting Hudson Integration Tests")
        
        tests = [
            ("Telegram Message Processing", self.test_telegram_webhook_message_processing),
            ("Login Command", self.test_login_command_webhook),
            ("Help Command", self.test_help_command_webhook),
            ("Gemini AI Integration", self.test_gemini_integration_via_webhook)
        ]
        
        passed = 0
        total = len(tests)
        
        for test_name, test_func in tests:
            if test_func():
                passed += 1
        
        success_rate = (passed / total * 100) if total > 0 else 0
        
        self.log(f"\n📊 Integration Test Results:")
        self.log(f"   Passed: {passed}/{total}")
        self.log(f"   Success Rate: {success_rate:.1f}%")
        
        return success_rate >= 75

def main():
    tester = HudsonIntegrationTester()
    success = tester.run_integration_tests()
    return 0 if success else 1

if __name__ == "__main__":
    import sys
    sys.exit(main())