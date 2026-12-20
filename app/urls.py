from django.contrib import admin
from django.urls import include, path
from django.shortcuts import render
from django.contrib.auth import views as auth_views
from django.contrib.auth.views import LogoutView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path('logout/', LogoutView.as_view(), name='logout'),
    path("", include("arp.urls", namespace="arp")),
]
