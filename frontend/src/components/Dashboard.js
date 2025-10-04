import React, { useState, useEffect, useContext } from 'react';
import { AuthContext } from '../App';
import axios from 'axios';
import {
  Calendar,
  Clock,
  Brain,
  Plus,
  Settings,
  Moon,
  Sun,
  LogOut,
  CheckCircle,
  AlertCircle,
  MessageCircle,
  BarChart3,
  List,
  User
} from 'lucide-react';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const API = `${BACKEND_URL}/api`;

const Dashboard = () => {
  const { user, logout } = useContext(AuthContext);
  const [isDark, setIsDark] = useState(false);
  const [activeTab, setActiveTab] = useState('overview');
  const [showSettings, setShowSettings] = useState(false);
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState({
    events: [],
    reminders: [],
    lists: [],
    memories: [],
    conversations: []
  });
  const [integrations, setIntegrations] = useState({
    google_calendar: false,
    outlook_calendar: false
  });

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    try {
      setLoading(true);
      const [events, reminders, lists, memories, conversations, integrationsStatus] = await Promise.all([
        axios.get(`${API}/events`),
        axios.get(`${API}/reminders`),
        axios.get(`${API}/lists`),
        axios.get(`${API}/memories`),
        axios.get(`${API}/conversations`),
        axios.get(`${API}/integrations/status`)
      ]);

      setData({
        events: events.data,
        reminders: reminders.data,
        lists: lists.data,
        memories: memories.data,
        conversations: conversations.data
      });
      
      setIntegrations(integrationsStatus.data);
    } catch (error) {
      console.error('Error fetching dashboard data:', error);
    } finally {
      setLoading(false);
    }
  };

  const getGreeting = () => {
    const hour = new Date().getHours();
    if (hour < 12) return 'Good Morning';
    if (hour < 17) return 'Good Afternoon';
    return 'Good Evening';
  };

  const getTodayEvents = () => {
    const today = new Date().toDateString();
    return data.events.filter(event => 
      new Date(event.start_datetime).toDateString() === today
    );
  };

  const getPendingReminders = () => {
    return data.reminders.filter(reminder => reminder.status === 'pending');
  };

  const getCompletionRate = () => {
    const total = data.reminders.length;
    const completed = data.reminders.filter(r => r.status === 'completed').length;
    return total > 0 ? Math.round((completed / total) * 100) : 0;
  };

  const handleGoogleCalendarConnect = async () => {
    try {
      const response = await axios.get(`${API}/auth/google/login`);
      window.open(response.data.authorization_url, '_blank');
    } catch (error) {
      console.error('Error initiating Google Calendar connection:', error);
    }
  };

  const handleDisconnectCalendar = async (provider) => {
    if (confirm(`Are you sure you want to disconnect ${provider} Calendar?`)) {
      try {
        if (provider === 'Google') {
          await axios.delete(`${API}/integrations/google/disconnect`);
        }
        // Refresh integration status
        fetchDashboardData();
      } catch (error) {
        console.error(`Error disconnecting ${provider} calendar:`, error);
        alert(`Failed to disconnect ${provider} Calendar. Please try again.`);
      }
    }
  };

  const handleCardClick = (tabName) => {
    setActiveTab(tabName);
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-slate-50 to-blue-50 flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto mb-4"></div>
          <p className="text-gray-600 text-lg">Loading your dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className={`min-h-screen transition-colors duration-300 ${
      isDark ? 'bg-gray-900 text-white' : 'bg-gradient-to-br from-slate-50 to-blue-50'
    }`} data-testid="dashboard">
      {/* Header */}
      <header className={`border-b transition-colors duration-300 ${
        isDark ? 'bg-gray-800 border-gray-700' : 'bg-white/80 backdrop-blur-lg border-gray-200'
      }`}>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex justify-between items-center h-16">
            {/* Left: Greeting */}
            <div className="flex items-center space-x-4">
              <h1 className="text-2xl font-bold text-transparent bg-clip-text bg-gradient-to-r from-blue-600 to-indigo-600">
                HUDSON
              </h1>
              <div className="hidden sm:block">
                <p className="text-lg font-medium">
                  {getGreeting()}, {user?.first_name || 'there'} 👋
                </p>
                <p className="text-sm text-gray-500">
                  Here's what Hudson's planned for you.
                </p>
              </div>
            </div>

            {/* Right: Controls */}
            <div className="flex items-center space-x-3">
              <button
                onClick={() => setIsDark(!isDark)}
                className={`p-2 rounded-lg transition-colors ${
                  isDark ? 'hover:bg-gray-700' : 'hover:bg-gray-100'
                }`}
                data-testid="theme-toggle"
              >
                {isDark ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
              </button>
              
              <button
                onClick={() => setShowSettings(!showSettings)}
                className={`p-2 rounded-lg transition-colors ${
                  isDark ? 'hover:bg-gray-700' : 'hover:bg-gray-100'
                }`}
                data-testid="settings-btn"
              >
                <Settings className="w-5 h-5" />
              </button>
              
              <button
                onClick={logout}
                className="p-2 rounded-lg text-red-500 hover:bg-red-50 transition-colors"
                data-testid="logout-btn"
              >
                <LogOut className="w-5 h-5" />
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* Navigation Tabs */}
      <nav className="border-b border-gray-200 bg-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex space-x-8">
            {[
              { id: 'overview', label: 'Overview', icon: BarChart3 },
              { id: 'events', label: 'Calendar', icon: Calendar },
              { id: 'reminders', label: 'Reminders', icon: Clock },
              { id: 'lists', label: 'Lists', icon: List },
              { id: 'memory', label: 'Memory', icon: Brain }
            ].map(tab => {
              const Icon = tab.icon;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`flex items-center space-x-2 py-4 px-1 border-b-2 font-medium text-sm transition-colors ${
                    activeTab === tab.id
                      ? 'border-blue-500 text-blue-600'
                      : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300'
                  }`}
                  data-testid={`tab-${tab.id}`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </nav>

      {/* Settings Modal */}
      {showSettings && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50" data-testid="settings-modal">
          <div className="bg-white rounded-lg p-6 w-full max-w-md mx-4">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-semibold">Settings</h2>
              <button 
                onClick={() => setShowSettings(false)}
                className="text-gray-500 hover:text-gray-700"
              >
                ✕
              </button>
            </div>
            
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span>Dark Mode</span>
                <button
                  onClick={() => setIsDark(!isDark)}
                  className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
                    isDark ? 'bg-blue-600' : 'bg-gray-200'
                  }`}
                >
                  <span className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
                    isDark ? 'translate-x-6' : 'translate-x-1'
                  }`} />
                </button>
              </div>
              
              <div className="border-t pt-4">
                <h3 className="font-medium mb-2">User Information</h3>
                <p className="text-sm text-gray-600">Username: {user?.username || 'Not set'}</p>
                <p className="text-sm text-gray-600">First Name: {user?.first_name || 'Not set'}</p>
                <p className="text-sm text-gray-600">Telegram ID: {user?.telegram_id}</p>
              </div>
              
              <div className="border-t pt-4">
                <h3 className="font-medium mb-2">Integrations</h3>
                <div className="space-y-2 text-sm">
                  <div className="flex justify-between">
                    <span>Google Calendar</span>
                    <span className={integrations.google_calendar ? 'text-green-600' : 'text-gray-500'}>
                      {integrations.google_calendar ? '✅ Connected' : '⚫ Not Connected'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span>Outlook Calendar</span>
                    <span className="text-gray-500">⚫ Coming Soon</span>
                  </div>
                </div>
              </div>
              
              <div className="border-t pt-4">
                <button
                  onClick={logout}
                  className="w-full bg-red-500 text-white px-4 py-2 rounded-lg hover:bg-red-600 transition-colors"
                >
                  Logout
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'overview' && (
          <div className="space-y-8" data-testid="overview-tab">
            {/* Quick Stats - Clickable */}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
              <div 
                className="stat-card cursor-pointer transform hover:scale-105 transition-all duration-200"
                onClick={() => handleCardClick('events')}
                data-testid="events-stat-card"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-white/80 text-sm">Today's Events</p>
                    <p className="text-3xl font-bold text-white">{getTodayEvents().length}</p>
                    <p className="text-white/60 text-xs mt-1">Click to view</p>
                  </div>
                  <Calendar className="w-8 h-8 text-white/60" />
                </div>
              </div>
              
              <div 
                className="dashboard-card cursor-pointer transform hover:scale-105 transition-all duration-200"
                onClick={() => handleCardClick('reminders')}
                data-testid="reminders-stat-card"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-gray-600 text-sm">Pending Reminders</p>
                    <p className="text-3xl font-bold text-gray-900">{getPendingReminders().length}</p>
                    <p className="text-gray-500 text-xs mt-1">Click to manage</p>
                  </div>
                  <Clock className="w-8 h-8 text-blue-500" />
                </div>
              </div>
              
              <div 
                className="dashboard-card cursor-pointer transform hover:scale-105 transition-all duration-200"
                onClick={() => handleCardClick('lists')}
                data-testid="lists-stat-card"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-gray-600 text-sm">Smart Lists</p>
                    <p className="text-3xl font-bold text-gray-900">{data.lists.length}</p>
                    <p className="text-gray-500 text-xs mt-1">Click to view</p>
                  </div>
                  <List className="w-8 h-8 text-green-500" />
                </div>
              </div>
              
              <div 
                className="dashboard-card cursor-pointer transform hover:scale-105 transition-all duration-200"
                onClick={() => handleCardClick('memory')}
                data-testid="memory-stat-card"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-gray-600 text-sm">Stored Memories</p>
                    <p className="text-3xl font-bold text-gray-900">{data.memories.length}</p>
                    <p className="text-gray-500 text-xs mt-1">Click to explore</p>
                  </div>
                  <Brain className="w-8 h-8 text-purple-500" />
                </div>
              </div>
            </div>

            {/* Calendar Integrations */}
            <div className="dashboard-card mb-8">
              <div className="flex items-center justify-between mb-6">
                <h3 className="text-xl font-semibold flex items-center gap-2">
                  <Calendar className="w-5 h-5 text-blue-500" />
                  Calendar Integrations
                </h3>
              </div>
              
              <div className="grid md:grid-cols-2 gap-4">
                {/* Google Calendar */}
                <div className={`p-4 rounded-lg border-2 transition-colors ${
                  integrations.google_calendar 
                    ? 'border-green-200 bg-green-50' 
                    : 'border-gray-200 bg-gray-50'
                }`}>
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-blue-500 rounded-lg flex items-center justify-center">
                        <Calendar className="w-4 h-4 text-white" />
                      </div>
                      <span className="font-medium">Google Calendar</span>
                    </div>
                    <div className={`w-3 h-3 rounded-full ${
                      integrations.google_calendar ? 'bg-green-500' : 'bg-gray-400'
                    }`}></div>
                  </div>
                  
                  <p className="text-sm text-gray-600 mb-3">
                    {integrations.google_calendar 
                      ? 'Connected - Your events sync automatically' 
                      : 'Connect to sync events and create calendar items via chat'}
                  </p>
                  
                  {!integrations.google_calendar && (
                    <button 
                      onClick={handleGoogleCalendarConnect}
                      className="w-full bg-blue-500 text-white px-4 py-2 rounded-lg hover:bg-blue-600 transition-colors text-sm font-medium"
                      data-testid="connect-google-calendar"
                    >
                      Connect Google Calendar
                    </button>
                  )}
                  
                  {integrations.google_calendar && (
                    <div className="space-y-2">
                      <div className="text-green-600 text-sm font-medium">
                        ✅ Connected and Active
                      </div>
                      <button 
                        onClick={() => handleDisconnectCalendar('Google')}
                        className="w-full bg-red-500 text-white px-4 py-2 rounded-lg hover:bg-red-600 transition-colors text-sm font-medium"
                        data-testid="disconnect-google-calendar"
                      >
                        Disconnect
                      </button>
                    </div>
                  )}
                </div>

                {/* Outlook Calendar */}
                <div className="p-4 rounded-lg border-2 border-gray-200 bg-gray-50">
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-orange-500 rounded-lg flex items-center justify-center">
                        <Calendar className="w-4 h-4 text-white" />
                      </div>
                      <span className="font-medium">Outlook Calendar</span>
                    </div>
                    <div className="w-3 h-3 rounded-full bg-gray-400"></div>
                  </div>
                  
                  <p className="text-sm text-gray-600 mb-3">
                    Coming soon - Microsoft Outlook integration
                  </p>
                  
                  <button 
                    disabled
                    className="w-full bg-gray-300 text-gray-500 px-4 py-2 rounded-lg cursor-not-allowed text-sm font-medium"
                  >
                    Coming Soon
                  </button>
                </div>
              </div>
            </div>

            {/* Today's Schedule */}
            <div className="grid lg:grid-cols-2 gap-8">
              <div className="dashboard-card">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-xl font-semibold flex items-center gap-2">
                    <Calendar className="w-5 h-5 text-blue-500" />
                    Today's Schedule
                  </h3>
                  <button className="text-blue-600 hover:text-blue-700 text-sm font-medium">
                    View All
                  </button>
                </div>
                
                {getTodayEvents().length > 0 ? (
                  <div className="space-y-3">
                    {getTodayEvents().slice(0, 3).map(event => (
                      <div key={event.id} className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                        <div className="w-2 h-2 bg-blue-500 rounded-full"></div>
                        <div className="flex-1">
                          <p className="font-medium">{event.title}</p>
                          <p className="text-sm text-gray-500">
                            {new Date(event.start_datetime).toLocaleTimeString([], {
                              hour: '2-digit',
                              minute: '2-digit'
                            })}
                          </p>
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-center py-8 text-gray-500">
                    <Calendar className="w-12 h-12 mx-auto mb-3 text-gray-300" />
                    <p>No events scheduled for today</p>
                  </div>
                )}
              </div>

              {/* Recent Activity */}
              <div className="dashboard-card">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-xl font-semibold flex items-center gap-2">
                    <MessageCircle className="w-5 h-5 text-green-500" />
                    Recent Conversations
                  </h3>
                </div>
                
                {data.conversations.length > 0 ? (
                  <div className="space-y-3">
                    {data.conversations.slice(0, 3).map(conv => (
                      <div key={conv.id} className="p-3 bg-gray-50 rounded-lg">
                        <p className="text-sm font-medium text-gray-900 mb-1">
                          {conv.message_text.substring(0, 50)}...
                        </p>
                        <p className="text-xs text-gray-500">
                          {new Date(conv.created_at).toLocaleString()}
                        </p>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-center py-8 text-gray-500">
                    <MessageCircle className="w-12 h-12 mx-auto mb-3 text-gray-300" />
                    <p>Start chatting with Hudson to see conversations here</p>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === 'events' && (
          <div className="dashboard-card" data-testid="events-tab">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-2xl font-bold flex items-center gap-3">
                <Calendar className="w-6 h-6 text-blue-500" />
                Calendar & Events
              </h2>
              <button className="btn-primary">
                <Plus className="w-4 h-4" />
                Add Event
              </button>
            </div>
            
            {data.events.length > 0 ? (
              <div className="space-y-4">
                {data.events.map(event => (
                  <div key={event.id} className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow">
                    <div className="flex items-start justify-between">
                      <div>
                        <h3 className="font-semibold text-lg">{event.title}</h3>
                        {event.description && (
                          <p className="text-gray-600 mt-1">{event.description}</p>
                        )}
                        <div className="flex items-center gap-4 mt-2 text-sm text-gray-500">
                          <span>📅 {new Date(event.start_datetime).toLocaleDateString()}</span>
                          <span>⏰ {new Date(event.start_datetime).toLocaleTimeString()}</span>
                          {event.location && <span>📍 {event.location}</span>}
                        </div>
                      </div>
                      <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                        event.calendar_source === 'google' ? 'bg-blue-100 text-blue-800' :
                        event.calendar_source === 'outlook' ? 'bg-orange-100 text-orange-800' :
                        'bg-gray-100 text-gray-800'
                      }`}>
                        {event.calendar_source}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-12">
                <Calendar className="w-16 h-16 mx-auto mb-4 text-gray-300" />
                <h3 className="text-lg font-medium text-gray-900 mb-2">No events yet</h3>
                <p className="text-gray-500 mb-4">Create your first event by chatting with Hudson or using the button above.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'reminders' && (
          <div className="dashboard-card" data-testid="reminders-tab">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-2xl font-bold flex items-center gap-3">
                <Clock className="w-6 h-6 text-blue-500" />
                Reminders
              </h2>
              <button className="btn-primary">
                <Plus className="w-4 h-4" />
                Add Reminder
              </button>
            </div>
            
            {data.reminders.length > 0 ? (
              <div className="space-y-4">
                {data.reminders.map(reminder => (
                  <div key={reminder.id} className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow">
                    <div className="flex items-start justify-between">
                      <div className="flex-1">
                        <h3 className="font-semibold text-lg">{reminder.title}</h3>
                        {reminder.description && (
                          <p className="text-gray-600 mt-1">{reminder.description}</p>
                        )}
                        <div className="flex items-center gap-4 mt-2 text-sm text-gray-500">
                          <span>⏰ {new Date(reminder.reminder_datetime).toLocaleString()}</span>
                          {reminder.is_recurring && <span>🔄 Recurring</span>}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                          reminder.status === 'pending' ? 'bg-yellow-100 text-yellow-800' :
                          reminder.status === 'completed' ? 'bg-green-100 text-green-800' :
                          reminder.status === 'snoozed' ? 'bg-blue-100 text-blue-800' :
                          'bg-gray-100 text-gray-800'
                        }`}>
                          {reminder.status}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-12">
                <Clock className="w-16 h-16 mx-auto mb-4 text-gray-300" />
                <h3 className="text-lg font-medium text-gray-900 mb-2">No reminders set</h3>
                <p className="text-gray-500 mb-4">Set your first reminder by chatting with Hudson.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'lists' && (
          <div className="dashboard-card" data-testid="lists-tab">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-2xl font-bold flex items-center gap-3">
                <List className="w-6 h-6 text-blue-500" />
                Smart Lists
              </h2>
              <button className="btn-primary">
                <Plus className="w-4 h-4" />
                Create List
              </button>
            </div>
            
            {data.lists.length > 0 ? (
              <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
                {data.lists.map(list => (
                  <div key={list.id} className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow">
                    <div className="flex items-center justify-between mb-3">
                      <h3 className="font-semibold text-lg">{list.name}</h3>
                      <span className="text-xs bg-gray-100 text-gray-600 px-2 py-1 rounded-full">
                        {list.category}
                      </span>
                    </div>
                    
                    <div className="space-y-2">
                      {list.items.slice(0, 3).map(item => (
                        <div key={item.id} className="flex items-center gap-2">
                          <div className={`w-4 h-4 rounded border-2 flex items-center justify-center ${
                            item.completed ? 'bg-green-500 border-green-500' : 'border-gray-300'
                          }`}>
                            {item.completed && <CheckCircle className="w-3 h-3 text-white" />}
                          </div>
                          <span className={`text-sm ${
                            item.completed ? 'line-through text-gray-500' : 'text-gray-900'
                          }`}>
                            {item.text}
                          </span>
                        </div>
                      ))}
                      {list.items.length > 3 && (
                        <p className="text-xs text-gray-500 mt-2">
                          +{list.items.length - 3} more items
                        </p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-12">
                <List className="w-16 h-16 mx-auto mb-4 text-gray-300" />
                <h3 className="text-lg font-medium text-gray-900 mb-2">No lists created</h3>
                <p className="text-gray-500 mb-4">Create your first list by chatting with Hudson.</p>
              </div>
            )}
          </div>
        )}

        {activeTab === 'memory' && (
          <div className="dashboard-card" data-testid="memory-tab">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-2xl font-bold flex items-center gap-3">
                <Brain className="w-6 h-6 text-blue-500" />
                Hudson Memory
              </h2>
            </div>
            
            {data.memories.length > 0 ? (
              <div className="space-y-4">
                {data.memories.map(memory => (
                  <div key={memory.id} className="border border-gray-200 rounded-lg p-4 hover:shadow-md transition-shadow">
                    <div className="flex items-start justify-between">
                      <div className="flex-1">
                        <h3 className="font-semibold text-lg">{memory.key}</h3>
                        <p className="text-gray-600 mt-1">{memory.value}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <span className={`px-2 py-1 rounded-full text-xs font-medium ${
                          memory.category === 'preference' ? 'bg-blue-100 text-blue-800' :
                          memory.category === 'fact' ? 'bg-green-100 text-green-800' :
                          'bg-gray-100 text-gray-800'
                        }`}>
                          {memory.category}
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-center py-12">
                <Brain className="w-16 h-16 mx-auto mb-4 text-gray-300" />
                <h3 className="text-lg font-medium text-gray-900 mb-2">No memories stored</h3>
                <p className="text-gray-500 mb-4">Tell Hudson about your preferences and important information.</p>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
};

export default Dashboard;