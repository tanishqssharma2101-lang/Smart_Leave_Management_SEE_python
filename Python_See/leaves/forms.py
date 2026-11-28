from django import forms
from django.contrib.auth.models import User
from django.utils import timezone

from .models import EmployeeProfile
from .services import validate_leave_request


class LoginForm(forms.Form):
    """Form for username and password authentication with clear placeholders."""

    username = forms.CharField(
        max_length=150,
        label='Username',
        widget=forms.TextInput(attrs={
            'placeholder': 'Enter your username (e.g. alice, manager)',
            'autocomplete': 'username',
            'class': 'form-control',
            'required': True,
        }),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
            'class': 'form-control',
            'required': True,
        }),
    )


class LeaveRequestForm(forms.Form):
    """Form for submitting a leave application; delegates validation to services."""

    from_date = forms.DateField(
        label='Start Date',
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-control',
            'required': True,
        }),
        help_text='First day of leave (inclusive). Sundays are automatically excluded.',
    )
    to_date = forms.DateField(
        label='End Date',
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': 'form-control',
            'required': True,
        }),
        help_text='Last day of leave (inclusive).',
    )
    reason = forms.CharField(
        max_length=200,
        label='Reason for Leave',
        widget=forms.TextInput(attrs={
            'placeholder': 'e.g. Annual Vacation, Medical Appointment, Family Event',
            'class': 'form-control',
            'required': True,
        }),
    )
    description = forms.CharField(
        label='Additional Description (Optional)',
        required=False,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'Provide any relevant context, handover plan, or contact details...',
            'class': 'form-control',
        }),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        today_iso = timezone.localdate().isoformat()
        self.fields['from_date'].widget.attrs['min'] = today_iso
        self.fields['to_date'].widget.attrs['min'] = today_iso

    def clean(self):
        cleaned_data = super().clean()
        from_date = cleaned_data.get('from_date')
        to_date = cleaned_data.get('to_date')
        reason = cleaned_data.get('reason')

        if from_date and to_date and self.user is not None:
            # Full validation against date logic, overlap, and balance
            cleaned_data['days'] = validate_leave_request(
                self.user,
                from_date,
                to_date,
                reason,
            )
        return cleaned_data


class ApproveLeaveForm(forms.Form):
    """Form for manager to approve request with optional remarks."""

    manager_remarks = forms.CharField(
        label='Manager Remarks (Optional)',
        required=False,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'Add notes, coverage arrangements, or well wishes...',
            'class': 'form-control',
        }),
    )


class RejectLeaveForm(forms.Form):
    """Form for manager to reject request with mandatory reason."""

    rejection_reason = forms.CharField(
        label='Rejection Reason (Mandatory)',
        required=True,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'Explain why this leave application is rejected (e.g. Project deadline, coverage shortfall)...',
            'class': 'form-control',
            'required': True,
        }),
    )


class AdjustEntitlementForm(forms.Form):
    """Controlled form for managers to adjust an employee's annual leave entitlement."""

    total_leave_entitlement = forms.IntegerField(
        label='New Annual Leave Entitlement (Days)',
        min_value=0,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'required': True,
        }),
    )
    reason = forms.CharField(
        label='Adjustment Reason / Audit Justification',
        required=True,
        widget=forms.Textarea(attrs={
            'rows': 3,
            'placeholder': 'Explain the reason for manual adjustment (e.g. Tenure bonus, carryover from previous year)...',
            'class': 'form-control',
            'required': True,
        }),
    )


class EmployeeAddForm(forms.Form):
    """Form for managers to create a new employee account."""

    username = forms.CharField(
        max_length=150,
        label='Username',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. david'}),
    )
    first_name = forms.CharField(
        max_length=150,
        label='First Name',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. David'}),
    )
    last_name = forms.CharField(
        max_length=150,
        label='Last Name',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Miller'}),
    )
    email = forms.EmailField(
        label='Email Address',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'david@leaveflow.com'}),
    )
    password = forms.CharField(
        label='Initial Password',
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Minimum 4 characters'}),
    )
    employee_id = forms.CharField(
        max_length=20,
        label='Employee ID',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. EMP004'}),
    )
    department = forms.CharField(
        max_length=100,
        label='Department',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Engineering, Sales, QA'}),
    )
    total_leave_entitlement = forms.IntegerField(
        label='Annual Entitlement (Days)',
        initial=12,
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control'}),
    )

    def clean_username(self):
        username = self.cleaned_data['username'].strip().lower()
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('A user with this username already exists.')
        return username

    def clean_employee_id(self):
        emp_id = self.cleaned_data['employee_id'].strip().upper()
        if EmployeeProfile.objects.filter(employee_id=emp_id).exists():
            raise forms.ValidationError('An employee with this Employee ID already exists.')
        return emp_id


class EmployeeEditForm(forms.Form):
    """Form for editing employee profile details."""

    first_name = forms.CharField(max_length=150, label='First Name', widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=150, label='Last Name', widget=forms.TextInput(attrs={'class': 'form-control'}))
    email = forms.EmailField(label='Email Address', widget=forms.EmailInput(attrs={'class': 'form-control'}))
    department = forms.CharField(max_length=100, label='Department', widget=forms.TextInput(attrs={'class': 'form-control'}))
