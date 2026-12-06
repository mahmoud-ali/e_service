from allauth.account.adapter import DefaultAccountAdapter
from django.urls import reverse

class NoNewUsersAccountAdapter(DefaultAccountAdapter):
    """ 
    Adapter to disable allauth new signups
    Used at equilang/settings.py with key ACCOUNT_ADAPTER

    https://django-allauth.readthedocs.io/en/latest/advanced.html#custom-redirects """
    
    def is_open_for_signup(self, request):
        """
        Checks whether or not the site is open for signups.

        Next to simply returning True/False you can also intervene the
        regular flow by raising an ImmediateHttpResponse
        """
        return False

    def get_login_redirect_url(self, request):
        if (
            request.user.is_authenticated
            and request.user.groups.filter(name='hr_audit').exists()
        ):
            return reverse('hr:audit_portal_home')
        return super().get_login_redirect_url(request)