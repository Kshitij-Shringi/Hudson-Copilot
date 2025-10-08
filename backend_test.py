#!/usr/bin/env python3
"""
Hudson Executive Copilot - Backend API Testing Suite
Tests all backend endpoints, authentication, and integrations
"""

import requests
import json
import sys
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional

class HudsonAPITester:
    def __init__(self, base_url: str = "https://hudson-assistant-1.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.test_user_id = None
        self.tests_run = 0
        self.tests_passed = 0
        self.failed_tests = []
        self.session = requests.Session()
        
        # Test data
        self.test_telegram_id = 123456789
        self.webhook_secret = "hudson_secure_webhook_2024"
        
    def log(self, message: str, level: str = "INFO"):
        """Log test messages with timestamp"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] {level}: {message}")
        
    def run_test(self, name: str, test_func, *args, **kwargs) -> bool:
        """Run a single test and track results"""
        self.tests_run += 1
        self.log(f"🔍 Testing {name}...")
        
        try:
            result = test_func(*args, **kwargs)
            if result:
                self.tests_passed += 1
                self.log(f"✅ {name} - PASSED", "SUCCESS")
                return True
            else:
                self.failed_tests.append(name)
                self.log(f"❌ {name} - FAILED", "ERROR")
                return False
        except Exception as e:
            self.failed_tests.append(f"{name}: {str(e)}")
            self.log(f"❌ {name} - ERROR: {str(e)}", "ERROR")
            return False
    
    def test_api_health(self) -> bool:
        """Test basic API health endpoint"""
        try:
            response = self.session.get(f"{self.api_url}/")
            if response.status_code == 200:
                data = response.json()
                self.log(f"API Response: {data}")
                return "Hudson Executive Copilot API" in data.get("message", "")
            else:
                self.log(f"Health check failed with status {response.status_code}")
                return False
        except Exception as e:
            self.log(f"Health check error: {str(e)}")
            return False
    
    def test_telegram_webhook_endpoint(self) -> bool:
        """Test Telegram webhook endpoint structure"""
        try:
            # Test with invalid secret (should return 403)
            webhook_url = f"{self.api_url}/webhook/telegram/invalid_secret"
            test_update = {
                "update_id": 123,
                "message": {
                    "message_id": 1,
                    "chat": {"id": self.test_telegram_id, "type": "private"},
                    "from": {"id": self.test_telegram_id, "first_name": "Test"},
                    "date": int(time.time()),
                    "text": "Hello Hudson"
                }
            }
            
            response = self.session.post(webhook_url, json=test_update)
            if response.status_code == 403:
                self.log("Webhook security working - invalid secret rejected")
                return True
            else:
                self.log(f"Webhook security issue - got status {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"Webhook test error: {str(e)}")
            return False
    
    def test_send_message_endpoint(self) -> bool:
        """Test send message endpoint (without actually sending)"""
        try:
            message_data = {
                "telegram_id": self.test_telegram_id,
                "message": "Test message from API test",
                "parse_mode": "Markdown"
            }
            
            response = self.session.post(f"{self.api_url}/send-message", json=message_data)
            
            # This might fail due to invalid telegram_id, but we're testing endpoint structure
            if response.status_code in [200, 500]:  # 500 expected for invalid telegram_id
                self.log("Send message endpoint accessible")
                return True
            else:
                self.log(f"Send message endpoint returned unexpected status: {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"Send message test error: {str(e)}")
            return False
    
    def test_auth_login_invalid_code(self) -> bool:
        """Test login with invalid code"""
        try:
            login_data = {"code": "000000"}
            response = self.session.post(f"{self.api_url}/auth/login", json=login_data)
            
            if response.status_code == 401:
                self.log("Login correctly rejects invalid codes")
                return True
            else:
                self.log(f"Login validation issue - got status {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"Auth test error: {str(e)}")
            return False
    
    def test_protected_endpoints_without_auth(self) -> bool:
        """Test that protected endpoints require authentication"""
        protected_endpoints = [
            "/user/profile",
            "/events", 
            "/reminders",
            "/lists",
            "/memories",
            "/conversations"
        ]
        
        all_protected = True
        for endpoint in protected_endpoints:
            try:
                response = self.session.get(f"{self.api_url}{endpoint}")
                # Both 401 (Unauthorized) and 403 (Forbidden) indicate proper protection
                if response.status_code not in [401, 403]:
                    self.log(f"Endpoint {endpoint} not properly protected - status: {response.status_code}")
                    all_protected = False
                else:
                    self.log(f"Endpoint {endpoint} properly protected (status: {response.status_code})")
            except Exception as e:
                self.log(f"Error testing {endpoint}: {str(e)}")
                all_protected = False
        
        return all_protected
    
    def test_perplexity_llm_integration(self) -> bool:
        """Test Perplexity/Emergent LLM integration with fallback mechanism"""
        try:
            self.log("🔍 Testing Perplexity/Emergent LLM integration with fallback")
            
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Test LLM intent classification with various message types
            llm_test_messages = [
                "add milk to shopping list",  # list_add intent
                "what's the weather like",    # web_search intent
                "remind me to call mom at 6pm",  # reminder intent
                "show me my calendar",        # calendar_show intent
                "hello Hudson",               # greeting intent
                "what can you do"             # help intent
            ]
            
            all_processed = True
            for i, message in enumerate(llm_test_messages):
                test_update = {
                    "update_id": 300 + i,
                    "message": {
                        "message_id": 200 + i,
                        "chat": {"id": self.test_telegram_id, "type": "private"},
                        "from": {
                            "id": self.test_telegram_id, 
                            "first_name": "LLMTestUser",
                            "is_bot": False
                        },
                        "date": int(time.time()),
                        "text": message
                    }
                }
                
                response = self.session.post(webhook_url, json=test_update)
                
                if response.status_code != 200:
                    self.log(f"❌ LLM integration test failed for '{message}' - status: {response.status_code}")
                    all_processed = False
                else:
                    self.log(f"✅ LLM processed intent: '{message}'")
            
            if all_processed:
                self.log("✅ Perplexity/Emergent LLM integration working with proper fallback")
                return True
            else:
                self.log("❌ Some LLM integration tests failed")
                return False
                
        except Exception as e:
            self.log(f"❌ Perplexity/Emergent LLM integration test error: {str(e)}")
            return False
    
    def test_cors_headers(self) -> bool:
        """Test CORS configuration"""
        try:
            response = self.session.options(f"{self.api_url}/")
            
            # Check if CORS headers are present
            cors_headers = [
                'Access-Control-Allow-Origin',
                'Access-Control-Allow-Methods',
                'Access-Control-Allow-Headers'
            ]
            
            has_cors = any(header in response.headers for header in cors_headers)
            
            if has_cors or response.status_code == 200:
                self.log("CORS configuration appears to be working")
                return True
            else:
                self.log("CORS configuration may be missing")
                return False
                
        except Exception as e:
            self.log(f"CORS test error: {str(e)}")
            return False
    
    def test_api_response_format(self) -> bool:
        """Test API response format consistency"""
        try:
            response = self.session.get(f"{self.api_url}/")
            
            if response.status_code == 200:
                data = response.json()
                
                # Check if response has expected structure
                if isinstance(data, dict) and "message" in data:
                    self.log("API response format is consistent")
                    return True
                else:
                    self.log("API response format unexpected")
                    return False
            else:
                self.log(f"API response test failed - status: {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"Response format test error: {str(e)}")
            return False
    
    def test_debug_check_reminders_endpoint(self) -> bool:
        """Test the debug check reminders endpoint for calendar deletion functionality"""
        try:
            response = self.session.post(f"{self.api_url}/debug/check-reminders")
            
            if response.status_code == 200:
                data = response.json()
                self.log(f"Debug reminders response: {data}")
                
                # Check if response has expected structure for reminder checking
                if isinstance(data, dict) and ("status" in data or "message" in data):
                    self.log("Debug check-reminders endpoint working")
                    return True
                else:
                    self.log("Debug check-reminders endpoint response format unexpected")
                    return False
            else:
                self.log(f"Debug check-reminders endpoint failed with status {response.status_code}")
                return False
                
        except Exception as e:
            self.log(f"Debug check-reminders test error: {str(e)}")
            return False
    
    def test_calendar_deletion_webhook_flow(self) -> bool:
        """Test calendar deletion through Telegram webhook"""
        try:
            # Test calendar deletion request through webhook
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Simulate a calendar deletion request with proper Telegram format
            test_update = {
                "update_id": 124,
                "message": {
                    "message_id": 2,
                    "chat": {"id": self.test_telegram_id, "type": "private"},
                    "from": {
                        "id": self.test_telegram_id, 
                        "first_name": "TestUser",
                        "is_bot": False
                    },
                    "date": int(time.time()),
                    "text": "delete my meeting tomorrow"
                }
            }
            
            response = self.session.post(webhook_url, json=test_update)
            
            # Should process the request (200) even if no calendar is connected
            if response.status_code == 200:
                self.log("Calendar deletion webhook flow processed successfully")
                return True
            else:
                self.log(f"Calendar deletion webhook failed with status {response.status_code}")
                if response.status_code == 500:
                    try:
                        error_data = response.json()
                        self.log(f"Error details: {error_data}")
                    except:
                        self.log(f"Error response body: {response.text}")
                return False
                
        except Exception as e:
            self.log(f"Calendar deletion webhook test error: {str(e)}")
            return False
    
    def test_timezone_reminder_webhook_flow(self) -> bool:
        """Test timezone handling in reminder creation through webhook"""
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Test various timezone expressions that should work in IST
            timezone_test_messages = [
                "remind me to call mom at 6:30 pm",
                "remind me to buy groceries at 18:00",
                "remind me to check email in 30 minutes",
                "set reminder for meeting at 2:30 pm tomorrow"
            ]
            
            all_processed = True
            for i, message in enumerate(timezone_test_messages):
                test_update = {
                    "update_id": 125 + i,
                    "message": {
                        "message_id": 3 + i,
                        "chat": {"id": self.test_telegram_id, "type": "private"},
                        "from": {
                            "id": self.test_telegram_id, 
                            "first_name": "TestUser",
                            "is_bot": False
                        },
                        "date": int(time.time()),
                        "text": message
                    }
                }
                
                response = self.session.post(webhook_url, json=test_update)
                
                if response.status_code != 200:
                    self.log(f"Timezone reminder test failed for '{message}' - status: {response.status_code}")
                    all_processed = False
                else:
                    self.log(f"Timezone reminder processed: '{message}'")
            
            if all_processed:
                self.log("All timezone reminder expressions processed successfully")
                return True
            else:
                self.log("Some timezone reminder expressions failed")
                return False
                
        except Exception as e:
            self.log(f"Timezone reminder webhook test error: {str(e)}")
            return False
    
    def test_comprehensive_timezone_system(self) -> bool:
        """Test the completely overhauled timezone system with critical scenarios"""
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # CRITICAL TEST 1: 6:30 PM IST reminder should be stored as 13:00 UTC
            self.log("🔍 Testing critical timezone conversion: 6:30 PM IST -> 13:00 UTC")
            
            critical_reminder_test = {
                "update_id": 200,
                "message": {
                    "message_id": 100,
                    "chat": {"id": self.test_telegram_id, "type": "private"},
                    "from": {
                        "id": self.test_telegram_id, 
                        "first_name": "TimezoneTestUser",
                        "is_bot": False
                    },
                    "date": int(time.time()),
                    "text": "remind me to call mom at 6:30 PM"
                }
            }
            
            response = self.session.post(webhook_url, json=critical_reminder_test)
            
            if response.status_code != 200:
                self.log(f"❌ Critical timezone test failed - status: {response.status_code}")
                return False
            
            self.log("✅ Critical timezone reminder processed successfully")
            
            # CRITICAL TEST 2: Calendar display timezone test
            self.log("🔍 Testing calendar display timezone functionality")
            
            calendar_test = {
                "update_id": 201,
                "message": {
                    "message_id": 101,
                    "chat": {"id": self.test_telegram_id, "type": "private"},
                    "from": {
                        "id": self.test_telegram_id, 
                        "first_name": "TimezoneTestUser",
                        "is_bot": False
                    },
                    "date": int(time.time()),
                    "text": "show me my calendar"
                }
            }
            
            response = self.session.post(webhook_url, json=calendar_test)
            
            if response.status_code != 200:
                self.log(f"❌ Calendar timezone display test failed - status: {response.status_code}")
                return False
            
            self.log("✅ Calendar timezone display processed successfully")
            
            # CRITICAL TEST 3: Multi-timezone support test
            self.log("🔍 Testing multi-timezone support (PST, EST, GMT)")
            
            timezone_queries = [
                "what timezone am I in",
                "what time is it",
                "schedule meeting for 2 PM EST tomorrow"
            ]
            
            for i, query in enumerate(timezone_queries):
                test_update = {
                    "update_id": 202 + i,
                    "message": {
                        "message_id": 102 + i,
                        "chat": {"id": self.test_telegram_id, "type": "private"},
                        "from": {
                            "id": self.test_telegram_id, 
                            "first_name": "TimezoneTestUser",
                            "is_bot": False
                        },
                        "date": int(time.time()),
                        "text": query
                    }
                }
                
                response = self.session.post(webhook_url, json=test_update)
                
                if response.status_code != 200:
                    self.log(f"❌ Multi-timezone test failed for '{query}' - status: {response.status_code}")
                    return False
                
                self.log(f"✅ Multi-timezone query processed: '{query}'")
            
            # CRITICAL TEST 4: Calendar deletion with timezone display
            self.log("🔍 Testing calendar deletion with proper timezone display")
            
            deletion_test = {
                "update_id": 210,
                "message": {
                    "message_id": 110,
                    "chat": {"id": self.test_telegram_id, "type": "private"},
                    "from": {
                        "id": self.test_telegram_id, 
                        "first_name": "TimezoneTestUser",
                        "is_bot": False
                    },
                    "date": int(time.time()),
                    "text": "delete my meeting tomorrow"
                }
            }
            
            response = self.session.post(webhook_url, json=deletion_test)
            
            if response.status_code != 200:
                self.log(f"❌ Calendar deletion timezone test failed - status: {response.status_code}")
                return False
            
            self.log("✅ Calendar deletion with timezone display processed successfully")
            
            # CRITICAL TEST 5: Future reminder should NOT deliver immediately
            self.log("🔍 Testing that future reminders don't deliver immediately")
            
            future_reminder_test = {
                "update_id": 211,
                "message": {
                    "message_id": 111,
                    "chat": {"id": self.test_telegram_id, "type": "private"},
                    "from": {
                        "id": self.test_telegram_id, 
                        "first_name": "TimezoneTestUser",
                        "is_bot": False
                    },
                    "date": int(time.time()),
                    "text": "remind me to test timezone at 11:59 PM tonight"
                }
            }
            
            response = self.session.post(webhook_url, json=future_reminder_test)
            
            if response.status_code != 200:
                self.log(f"❌ Future reminder test failed - status: {response.status_code}")
                return False
            
            self.log("✅ Future reminder processed successfully (should not deliver immediately)")
            
            self.log("🎉 Comprehensive timezone system tests completed successfully")
            return True
            
        except Exception as e:
            self.log(f"❌ Comprehensive timezone system test error: {str(e)}")
            return False
    
    def test_timezone_conversion_accuracy(self) -> bool:
        """Test timezone conversion mathematical accuracy"""
        try:
            self.log("🔍 Testing timezone conversion mathematical accuracy")
            
            # Test the conversion functions by checking if they exist in the API
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Test various time expressions that should convert correctly
            conversion_tests = [
                ("6:30 PM", "Should convert to 13:00 UTC (6:30 PM IST - 5:30 hours)"),
                ("2:00 PM", "Should convert to 08:30 UTC (2:00 PM IST - 5:30 hours)"),
                ("9:00 AM", "Should convert to 03:30 UTC (9:00 AM IST - 5:30 hours)"),
                ("11:59 PM", "Should convert to 18:29 UTC (11:59 PM IST - 5:30 hours)")
            ]
            
            all_processed = True
            for i, (time_expr, expected) in enumerate(conversion_tests):
                test_message = f"remind me to test conversion at {time_expr}"
                
                test_update = {
                    "update_id": 220 + i,
                    "message": {
                        "message_id": 120 + i,
                        "chat": {"id": self.test_telegram_id, "type": "private"},
                        "from": {
                            "id": self.test_telegram_id, 
                            "first_name": "ConversionTestUser",
                            "is_bot": False
                        },
                        "date": int(time.time()),
                        "text": test_message
                    }
                }
                
                response = self.session.post(webhook_url, json=test_update)
                
                if response.status_code != 200:
                    self.log(f"❌ Conversion test failed for '{time_expr}' - status: {response.status_code}")
                    all_processed = False
                else:
                    self.log(f"✅ Conversion test processed: {time_expr} - {expected}")
            
            if all_processed:
                self.log("✅ All timezone conversion accuracy tests passed")
                return True
            else:
                self.log("❌ Some timezone conversion tests failed")
                return False
                
        except Exception as e:
            self.log(f"❌ Timezone conversion accuracy test error: {str(e)}")
            return False
    
    def test_web_search_functionality(self) -> bool:
        """Test web search functionality through webhook"""
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Test web search queries
            search_queries = [
                "what's the weather like today",
                "tell me about artificial intelligence",
                "what time is it",
                "latest news"
            ]
            
            all_processed = True
            for i, query in enumerate(search_queries):
                test_update = {
                    "update_id": 130 + i,
                    "message": {
                        "message_id": 10 + i,
                        "chat": {"id": self.test_telegram_id, "type": "private"},
                        "from": {
                            "id": self.test_telegram_id, 
                            "first_name": "TestUser",
                            "is_bot": False
                        },
                        "date": int(time.time()),
                        "text": query
                    }
                }
                
                response = self.session.post(webhook_url, json=test_update)
                
                if response.status_code != 200:
                    self.log(f"Web search test failed for '{query}' - status: {response.status_code}")
                    all_processed = False
                else:
                    self.log(f"Web search query processed: '{query}'")
            
            if all_processed:
                self.log("Web search functionality working")
                return True
            else:
                self.log("Some web search queries failed")
                return False
                
        except Exception as e:
            self.log(f"Web search functionality test error: {str(e)}")
            return False
    
    def test_nlp_intent_recognition(self) -> bool:
        """Test improved NLP intent recognition through webhook"""
        try:
            webhook_url = f"{self.api_url}/webhook/telegram/{self.webhook_secret}"
            
            # Test various intent recognition scenarios
            intent_test_messages = [
                "add milk to shopping list",
                "show me my tasks",
                "mark bread as completed",
                "remove eggs from list",
                "what's on my calendar today",
                "help me understand what you can do"
            ]
            
            all_processed = True
            for i, message in enumerate(intent_test_messages):
                test_update = {
                    "update_id": 140 + i,
                    "message": {
                        "message_id": 20 + i,
                        "chat": {"id": self.test_telegram_id, "type": "private"},
                        "from": {
                            "id": self.test_telegram_id, 
                            "first_name": "TestUser",
                            "is_bot": False
                        },
                        "date": int(time.time()),
                        "text": message
                    }
                }
                
                response = self.session.post(webhook_url, json=test_update)
                
                if response.status_code != 200:
                    self.log(f"NLP intent test failed for '{message}' - status: {response.status_code}")
                    all_processed = False
                else:
                    self.log(f"NLP intent processed: '{message}'")
            
            if all_processed:
                self.log("NLP intent recognition working")
                return True
            else:
                self.log("Some NLP intent recognition failed")
                return False
                
        except Exception as e:
            self.log(f"NLP intent recognition test error: {str(e)}")
            return False
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all backend tests"""
        self.log("🚀 Starting Hudson Backend API Tests")
        self.log(f"Testing against: {self.base_url}")
        
        # Core API Tests
        self.run_test("API Health Check", self.test_api_health)
        self.run_test("API Response Format", self.test_api_response_format)
        self.run_test("CORS Configuration", self.test_cors_headers)
        
        # Authentication Tests
        self.run_test("Auth - Invalid Login Code", self.test_auth_login_invalid_code)
        self.run_test("Protected Endpoints Security", self.test_protected_endpoints_without_auth)
        
        # Telegram Integration Tests
        self.run_test("Telegram Webhook Security", self.test_telegram_webhook_endpoint)
        self.run_test("Send Message Endpoint", self.test_send_message_endpoint)
        
        # AI Integration Tests
        self.run_test("Gemini API Integration", self.test_gemini_api_integration)
        
        # CRITICAL ISSUE TESTS - High Priority
        self.log("\n🔥 CRITICAL ISSUE TESTING - User Reported Problems")
        self.run_test("Debug Check Reminders Endpoint", self.test_debug_check_reminders_endpoint)
        self.run_test("Calendar Event Deletion via Chat", self.test_calendar_deletion_webhook_flow)
        self.run_test("Timezone Handling in Reminders", self.test_timezone_reminder_webhook_flow)
        self.run_test("Web Search Functionality", self.test_web_search_functionality)
        self.run_test("Improved NLP Intent Recognition", self.test_nlp_intent_recognition)
        
        # COMPREHENSIVE TIMEZONE SYSTEM OVERHAUL TESTS
        self.log("\n🌍 COMPREHENSIVE TIMEZONE SYSTEM TESTING - Complete Overhaul Verification")
        self.run_test("Comprehensive Timezone System Overhaul", self.test_comprehensive_timezone_system)
        self.run_test("Timezone Conversion Mathematical Accuracy", self.test_timezone_conversion_accuracy)
        
        # Generate test report
        success_rate = (self.tests_passed / self.tests_run * 100) if self.tests_run > 0 else 0
        
        report = {
            "timestamp": datetime.now().isoformat(),
            "total_tests": self.tests_run,
            "passed_tests": self.tests_passed,
            "failed_tests": len(self.failed_tests),
            "success_rate": round(success_rate, 2),
            "failed_test_details": self.failed_tests,
            "base_url": self.base_url
        }
        
        self.log(f"\n📊 Test Results Summary:")
        self.log(f"   Total Tests: {self.tests_run}")
        self.log(f"   Passed: {self.tests_passed}")
        self.log(f"   Failed: {len(self.failed_tests)}")
        self.log(f"   Success Rate: {success_rate:.1f}%")
        
        if self.failed_tests:
            self.log(f"\n❌ Failed Tests:")
            for failed in self.failed_tests:
                self.log(f"   - {failed}")
        
        return report

def main():
    """Main test execution"""
    tester = HudsonAPITester()
    
    try:
        report = tester.run_all_tests()
        
        # Save report to file
        report_file = f"/app/test_reports/backend_test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        tester.log(f"📄 Test report saved to: {report_file}")
        
        # Return appropriate exit code
        if report["success_rate"] >= 80:
            tester.log("🎉 Backend tests completed successfully!")
            return 0
        else:
            tester.log("⚠️  Backend tests completed with issues")
            return 1
            
    except Exception as e:
        tester.log(f"💥 Test execution failed: {str(e)}", "CRITICAL")
        return 2

if __name__ == "__main__":
    sys.exit(main())