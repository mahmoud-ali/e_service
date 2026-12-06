from django.contrib.auth.views import LoginView, LogoutView
from django.urls import reverse_lazy


class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'

    def get_success_url(self):
        url = self.get_redirect_url()
        if url:
            return url
        if (
            self.request.user.is_authenticated
            and self.request.user.groups.filter(name='hr_audit').exists()
        ):
            return reverse_lazy('hr:audit_portal_home')
        return super().get_success_url()


class CustomLogoutView(LogoutView):
    next_page = reverse_lazy('account_login')


login_view = CustomLoginView.as_view()
logout_view = CustomLogoutView.as_view()