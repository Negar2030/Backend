from django.contrib import admin
from django.utils.html import format_html
from .models import Skill, SkillAlias, Project, ProjectMember


class ProjectMemberInline(admin.TabularInline):
    model = ProjectMember
    extra = 1
    autocomplete_fields = ['user']
    readonly_fields = ['joined_at']


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'created_at')
    search_fields = ('name',)
    ordering = ('name',)


@admin.register(SkillAlias)
class SkillAliasAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'skill')
    list_filter = ('skill',)
    search_fields = ('name', 'skill__name')


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'avatar_preview',
        'title',
        'creator',
        'capacity',
        'current_members_count',
        'status',
        'created_at',
    )
    list_filter = ('status', 'created_at')
    search_fields = ('title', 'description', 'creator__username', 'creator__email')
    filter_horizontal = ('skills',)
    inlines = [ProjectMemberInline]
    readonly_fields = ('avatar_preview', 'created_at', 'updated_at')

    @admin.display(description="Avatar")
    def avatar_preview(self, obj):
        if obj.avatar:
            return format_html(
                '<img src="{}" style="width: 36px; height: 36px; border-radius: 50%; object-fit: cover;" />',
                obj.avatar.url,
            )
        return "—"

    @admin.display(description="Members")
    def current_members_count(self, obj):
        return obj.members.count()


@admin.register(ProjectMember)
class ProjectMemberAdmin(admin.ModelAdmin):
    list_display = ('id', 'project', 'user', 'joined_at')
    list_filter = ('joined_at', 'project')
    search_fields = ('project__title', 'user__username', 'user__email')
    readonly_fields = ('joined_at',)
