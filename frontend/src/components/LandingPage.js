import React from 'react';
import { useNavigate } from 'react-router-dom';
import { MessageCircle, Calendar, Clock, Brain, BarChart3, Smartphone, ArrowRight, CheckCircle } from 'lucide-react';

const LandingPage = () => {
  const navigate = useNavigate();

  const handleTelegramClick = () => {
    window.open('https://t.me/YourHudsonBot', '_blank');
  };

  const handleDashboardClick = () => {
    navigate('/login');
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-50">
      {/* Hero Section */}
      <section className="hero-gradient relative min-h-screen flex items-center justify-center px-4 sm:px-6 lg:px-8">
        <div className="max-w-7xl mx-auto">
          <div className="grid lg:grid-cols-2 gap-12 items-center">
            {/* Left Content */}
            <div className="text-center lg:text-left">
              <div className="mb-8">
                <h1 className="heading-primary mb-6 fade-in">
                  HUDSON
                </h1>
                <p className="heading-secondary mb-8 slide-up">
                  Your Executive Copilot
                </p>
                <p className="text-xl text-gray-600 mb-8 leading-relaxed slide-up" style={{animationDelay: '0.2s'}}>
                  "A calm, capable assistant that organizes your world —<br />
                  through simple, human conversation."
                </p>
              </div>
              
              {/* CTA Buttons */}
              <div className="flex flex-col sm:flex-row gap-4 mb-6 slide-up" style={{animationDelay: '0.4s'}}>
                <button 
                  onClick={handleTelegramClick}
                  className="btn-primary group"
                  data-testid="telegram-cta-btn"
                >
                  <MessageCircle className="w-5 h-5" />
                  Chat with Hudson on Telegram
                  <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
                </button>
                <button 
                  onClick={handleDashboardClick}
                  className="btn-secondary"
                  data-testid="dashboard-cta-btn"
                >
                  <BarChart3 className="w-5 h-5" />
                  Open Dashboard
                </button>
              </div>
              
              <p className="text-sm text-gray-500 slide-up" style={{animationDelay: '0.6s'}}>
                Start chatting instantly — no setup required.
              </p>
            </div>
            
            {/* Right Visual */}
            <div className="flex justify-center lg:justify-end">
              <div className="relative">
                <div className="floating">
                  <img 
                    src="https://images.unsplash.com/photo-1483058712412-4245e9b90334?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NzR8MHwxfHNlYXJjaHwyfHxwcm9kdWN0aXZpdHl8ZW58MHx8fHwxNzU5NTc2ODQyfDA&ixlib=rb-4.1.0&q=85"
                    alt="Modern workspace"
                    className="w-96 h-96 object-cover rounded-3xl shadow-2xl"
                  />
                </div>
                <div className="absolute -bottom-4 -left-4 bg-white rounded-2xl p-4 shadow-xl">
                  <div className="flex items-center gap-3">
                    <div className="w-3 h-3 bg-green-500 rounded-full animate-pulse"></div>
                    <span className="text-sm font-medium text-gray-700">Hudson is online</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Why Hudson Section */}
      <section className="py-20 px-4 sm:px-6 lg:px-8 bg-white">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16">
            <h2 className="text-4xl font-bold text-gray-900 mb-4">Why Hudson?</h2>
            <p className="text-xl text-gray-600">Built for the way you actually work</p>
          </div>
          
          <div className="grid md:grid-cols-3 gap-8">
            <div className="card-feature text-center">
              <div className="feature-icon blue mx-auto">
                <MessageCircle />
              </div>
              <h3 className="text-xl font-semibold mb-3">Bot-First Design</h3>
              <p className="text-gray-600">Do everything by chatting — the dashboard just enhances.</p>
            </div>
            
            <div className="card-feature text-center">
              <div className="feature-icon mint mx-auto">
                <Clock />
              </div>
              <h3 className="text-xl font-semibold mb-3">Always On Time</h3>
              <p className="text-gray-600">Reminders and events that run perfectly, without fail.</p>
            </div>
            
            <div className="card-feature text-center">
              <div className="feature-icon lilac mx-auto">
                <Brain />
              </div>
              <h3 className="text-xl font-semibold mb-3">Unified & Calm</h3>
              <p className="text-gray-600">Manage calendars, lists, and memories — all in one flow.</p>
            </div>
          </div>
        </div>
      </section>

      {/* Conversational Demo */}
      <section className="py-20 px-4 sm:px-6 lg:px-8 bg-gray-50">
        <div className="max-w-6xl mx-auto">
          <div className="grid lg:grid-cols-2 gap-12 items-center">
            <div className="order-2 lg:order-1">
              <div className="bg-white rounded-2xl p-6 shadow-lg">
                <div className="chat-bubble user">
                  Remind me to call mom this weekend
                </div>
                <div className="chat-bubble bot">
                  Perfect! Sunday 6 PM sound good?
                </div>
                <div className="chat-bubble user">
                  Yes, perfect!
                </div>
                <div className="chat-bubble bot">
                  ✅ All set! I'll remind you to call mom on Sunday at 6 PM.
                </div>
              </div>
            </div>
            
            <div className="order-1 lg:order-2">
              <h2 className="text-4xl font-bold text-gray-900 mb-6">Natural Conversation</h2>
              <p className="text-xl text-gray-600 mb-6 leading-relaxed">
                Hudson isn't command-driven. It listens, understands, and responds conversationally.
              </p>
              <p className="text-gray-600">
                No complex menus or forms — just chat naturally and get things done.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Feature Highlight Grid */}
      <section className="py-20 px-4 sm:px-6 lg:px-8 bg-white">
        <div className="max-w-6xl mx-auto">
          <div className="text-center mb-16">
            <h2 className="text-4xl font-bold text-gray-900 mb-4">Everything You Need</h2>
            <p className="text-xl text-gray-600">Dashboard + Bot harmony</p>
          </div>
          
          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-6">
            <div className="card-feature">
              <div className="feature-icon blue">
                <Calendar />
              </div>
              <h3 className="text-lg font-semibold mb-2">Calendar & Events</h3>
              <p className="text-gray-600 text-sm">Sync with Google or Outlook effortlessly</p>
            </div>
            
            <div className="card-feature">
              <div className="feature-icon mint">
                <Clock />
              </div>
              <h3 className="text-lg font-semibold mb-2">Reminders</h3>
              <p className="text-gray-600 text-sm">Never miss the small things again</p>
            </div>
            
            <div className="card-feature">
              <div className="feature-icon lilac">
                <Brain />
              </div>
              <h3 className="text-lg font-semibold mb-2">Memory</h3>
              <p className="text-gray-600 text-sm">Hudson remembers your preferences and context</p>
            </div>
            
            <div className="card-feature">
              <div className="feature-icon blue">
                <BarChart3 />
              </div>
              <h3 className="text-lg font-semibold mb-2">Dashboard View</h3>
              <p className="text-gray-600 text-sm">Visualize your world beautifully</p>
            </div>
          </div>
        </div>
      </section>

      {/* Final CTA Section */}
      <section className="py-20 px-4 sm:px-6 lg:px-8 bg-gradient-to-r from-blue-600 to-indigo-600 text-white">
        <div className="max-w-4xl mx-auto text-center">
          <h2 className="text-4xl font-bold mb-6">
            Talk to Hudson — the assistant that feels human.
          </h2>
          
          <div className="flex flex-col sm:flex-row gap-4 justify-center mb-8">
            <button 
              onClick={handleTelegramClick}
              className="bg-white text-blue-600 px-8 py-4 rounded-xl font-semibold hover:bg-gray-50 transition-colors inline-flex items-center justify-center gap-2"
              data-testid="final-telegram-btn"
            >
              <MessageCircle className="w-5 h-5" />
              Chat on Telegram
            </button>
            <button 
              onClick={handleDashboardClick}
              className="bg-transparent border-2 border-white text-white px-8 py-4 rounded-xl font-semibold hover:bg-white hover:text-blue-600 transition-colors inline-flex items-center justify-center gap-2"
              data-testid="final-dashboard-btn"
            >
              <BarChart3 className="w-5 h-5" />
              Open Dashboard
            </button>
          </div>
          
          <p className="text-blue-100 text-lg">
            Start free — no signup, no downloads.
          </p>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-gray-900 text-white py-12 px-4 sm:px-6 lg:px-8">
        <div className="max-w-6xl mx-auto">
          <div className="grid md:grid-cols-3 gap-8">
            <div>
              <h3 className="text-2xl font-bold mb-4">HUDSON</h3>
              <p className="text-gray-400">
                Your Executive Copilot — organized, aware, and ready.
              </p>
            </div>
            
            <div>
              <h4 className="font-semibold mb-4">Features</h4>
              <ul className="space-y-2 text-gray-400">
                <li className="flex items-center gap-2">
                  <CheckCircle className="w-4 h-4 text-green-400" />
                  Calendar Management
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle className="w-4 h-4 text-green-400" />
                  Smart Reminders
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle className="w-4 h-4 text-green-400" />
                  Personal Memory
                </li>
                <li className="flex items-center gap-2">
                  <Smartphone className="w-4 h-4 text-blue-400" />
                  WhatsApp (Coming Soon)
                </li>
              </ul>
            </div>
            
            <div>
              <h4 className="font-semibold mb-4">Support</h4>
              <p className="text-gray-400 mb-2">Need help?</p>
              <p className="text-blue-400">@HudsonSupport</p>
            </div>
          </div>
          
          <div className="border-t border-gray-800 mt-8 pt-8 text-center text-gray-400">
            <p className="mb-2">Built with ❤️ using FastAPI, React & Telegram Bot API</p>
            <p>© 2025 Hudson Technologies</p>
          </div>
        </div>
      </footer>
    </div>
  );
};

export default LandingPage;