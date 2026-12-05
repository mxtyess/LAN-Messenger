from django.contrib.auth import views as auth_views
from django.urls import include, path
from messenger.views import login_view, static_asset, manifest

urlpatterns = [
    path('accounts/login/', login_view, name='login'),
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('static/<path:asset>', static_asset),
    path('manifest.webmanifest', manifest, name='manifest'),
    path('', include('messenger.urls')),
]
