from django.contrib import admin

# Register your models here.

from .models import Country, Region, City, PostalCode

admin.site.register(Country)
admin.site.register(Region)
admin.site.register(City)
admin.site.register(PostalCode)
