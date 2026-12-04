from django.contrib.auth.views import LogoutView
from django.urls import path, reverse_lazy

from . import views


app_name = 'cabinet'
urlpatterns = [
    path('', views.catalog, name='catalog'),
    path('login/', views.CabinetLoginView.as_view(
        next_page=reverse_lazy('cabinet:catalog'),
    ), name='login'),
    path('logout/', LogoutView.as_view(next_page=reverse_lazy('cabinet:login')), name='logout'),
    path('categories/add/', views.add_category, name='category_add'),
    path('categories/<int:pk>/delete/', views.delete_category, name='category_delete'),
    path('documents/add/', views.edit_document, name='document_add'),
    path('documents/<int:pk>/', views.document, name='document'),
    path('documents/<int:pk>/preview/', views.preview, name='preview'),
    path('documents/<int:pk>/download/', views.download, name='download'),
    path('documents/<int:pk>/edit/', views.edit_document, name='document_edit'),
    path('documents/<int:pk>/delete/', views.delete_document, name='document_delete'),
    path('managers/', views.managers, name='managers'),
    path('managers/add/', views.edit_manager, name='manager_add'),
    path('managers/<int:pk>/edit/', views.edit_manager, name='manager_edit'),
    path('managers/<int:pk>/delete/', views.delete_manager, name='manager_delete'),
]
