from django.contrib import admin

from core.models import BillItem, Session, SessionMember, User

admin.site.register(User)
admin.site.register(Session)
admin.site.register(SessionMember)
admin.site.register(BillItem)
