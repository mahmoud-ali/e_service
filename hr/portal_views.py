import json

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.views.generic import View

from hr.calculations import Badalat_3lawat, BadalatModir3am
from hr.models import (
    Drajat3lawat,
    EmployeeBasic,
    EmployeeMajlisEl2dara,
    HikalWazifi,
    PayrollDetail,
    PayrollDetailMajlisEl2dara,
    PayrollDetailTa3agodMosimi,
    PayrollDetailWi7datMosa3ida,
    PayrollSummary,
    Settings,
)
from hr.payroll import HrSettings

HR_AUDIT_GROUP = "hr_audit"


class HrAuditPermissionMixin(UserPassesTestMixin):
    def test_func(self):
        return (
            self.request.user.is_authenticated
            and self.request.user.groups.filter(name=HR_AUDIT_GROUP).exists()
        )

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        return render(
            self.request,
            "hr/audit_portal/forbidden.html",
            status=403,
        )


def get_employee_department_display(employee: EmployeeBasic) -> str:
    if employee.edara_3ama:
        return str(employee.edara_3ama)
    if employee.hikal_wazifi:
        return str(employee.hikal_wazifi)
    return "غير محدد"


def get_employee_sub_department_display(employee: EmployeeBasic) -> str:
    if employee.edara_far3ia:
        return str(employee.edara_far3ia)
    return "-"


def _format_breakdown_items(items):
    return [
        {
            "label": label,
            "amount": round(float(amount), 2),
            "formatted": f"{float(amount):,.2f}",
            "is_subtotal": is_subtotal,
        }
        for label, amount, is_subtotal in items
    ]


def _build_badalat_breakdown(badal: Badalat_3lawat):
    items = [
        ("ابتدائي", badal.abtdai, False),
        ("غلاء معيشة", badal.galaa_m3isha, False),
        ("الأساسي", badal.asasi, True),
        ("طبيعة عمل", badal.tabi3at_3mal, False),
        ("تمثيل", badal.tamtheel, False),
        ("مهنة", badal.mihna, False),
        ("معادن", badal.ma3adin, False),
        ("مخاطر", badal.makhatir, False),
        ("عدوى", badal.aadoa, False),
    ]
    if badal.calculate_mokaf2t_ada2:
        items.append(("مكافأة أداء", badal.mokaf2at_2da2, False))
    items.extend(
        [
            ("بدل قسيمة", badal.ajtima3ia_gasima, False),
            ("بدل أطفال", badal.ajtima3ia_atfal, False),
            ("بدل مؤهل", badal.moahil, False),
            ("شخصية", badal.shakhsia, False),
        ]
    )
    return _format_breakdown_items(items)


def _build_modir3am_breakdown(badal_modir: BadalatModir3am):
    items = [
        ("الفئة الإبتدائية", badal_modir.abtdai, False),
        ("غلاء معيشة", badal_modir.galaa_m3isha, False),
        ("طبيعة عمل", badal_modir.tabi3at_3mal, False),
        ("بدل مسؤولية", badal_modir.mas2olia, False),
        ("بدل قسيمة", badal_modir.ajtima3ia_gasima, False),
        ("بدل أطفال", badal_modir.ajtima3ia_atfal, False),
        ("بدل مؤهل", badal_modir.moahil, False),
    ]
    return _format_breakdown_items(items)


def _badalat_from_payroll_detail(detail: PayrollDetail) -> Badalat_3lawat:
    return Badalat_3lawat(
        detail.abtdai,
        detail.galaa_m3isha,
        shakhsia=detail.shakhsia,
        aadoa=detail.aadoa,
        calculate_mokaf2t_ada2=detail.calculate_mokaf2t_ada2,
        mokaf2at_2da2=detail.mokaf2at_2da2,
        gasima=detail.gasima,
        atfal=detail.atfal,
        moahil=detail.moahil,
        ma3adin=detail.ma3adin,
        month=detail.payroll_master.month,
        year=detail.payroll_master.year,
    )


def _compute_live_salary_and_breakdown(
    employee: EmployeeBasic,
    hr_settings: HrSettings,
    drajat_map: dict,
):
    if employee.no3_2lertibat == EmployeeBasic.NO3_2LERTIBAT_TA3AGOD_MOSIMI:
        if employee.draja_wazifia <= 9:
            val = round(
                hr_settings.get_code_as_float(Settings.SETTINGS_TA3AGODMOSIMI_MOZAF), 2
            )
        else:
            val = round(
                hr_settings.get_code_as_float(Settings.SETTINGS_TA3AGODMOSIMI_3AMIL), 2
            )
        return val, _format_breakdown_items([("مرتب التعاقد الموسمي", val, False)])

    if employee.no3_2lertibat == EmployeeBasic.NO3_2LERTIBAT_MAJLIS_EL2DARA:
        position = EmployeeMajlisEl2dara.POSITION_3ODO
        try:
            position = employee.majlis_el2dara.position
        except EmployeeMajlisEl2dara.DoesNotExist:
            pass

        if position == EmployeeMajlisEl2dara.POSITION_MODIR_3AM:
            asasi = hr_settings.get_code_as_float(Settings.SETTINGS_MODIR_3AM_ASAI)
            moahil = hr_settings.get_code_as_float(
                Settings.MOAHIL_PREFIX + employee.moahil
            )
            atfal = employee.atfal * hr_settings.get_code_as_float(
                Settings.SETTINGS_ATFAL
            )
            gasima = (
                hr_settings.get_code_as_float(Settings.SETTINGS_GASIMA)
                if employee.gasima
                else 0
            )
            badal_modir = BadalatModir3am(
                abtdai=asasi,
                gasima=gasima,
                atfal=atfal,
                moahil=moahil,
            )
            return round(badal_modir.ajmali_almoratab, 2), _build_modir3am_breakdown(
                badal_modir
            )

        if position == EmployeeMajlisEl2dara.POSITION_R2IS_2LMAJLIS:
            val = round(
                hr_settings.get_code_as_float(
                    Settings.SETTINGS_MAJLIS_EL2DARA_R2IS_2LMAJLIS
                ),
                2,
            )
        else:
            val = round(
                hr_settings.get_code_as_float(Settings.SETTINGS_MAJLIS_EL2DARA_3ODO), 2
            )
        return val, _format_breakdown_items([("مكافأة مجلس الإدارة", val, False)])

    draj_obj = drajat_map.get((employee.draja_wazifia, employee.alawa_sanawia))
    if not draj_obj:
        return None, []

    if employee.no3_2lertibat == EmployeeBasic.NO3_2LERTIBAT_2L7ag:
        badal = Badalat_3lawat(
            draj_obj.abtdai,
            draj_obj.galaa_m3isha,
            shakhsia=draj_obj.shakhsia,
            ma3adin=draj_obj.ma3adin,
            calculate_mokaf2t_ada2=False,
        )
        return round(badal.ajmali_almoratab, 2), _build_badalat_breakdown(badal)

    gasima = (
        hr_settings.get_code_as_float(Settings.SETTINGS_GASIMA)
        if employee.gasima
        else 0
    )
    aadoa = hr_settings.get_code_as_float(
        f"{Settings.SETTINGS_AADOA}_daraja_{employee.draja_wazifia}"
    )
    calculate_mokaf2t_ada2 = hr_settings.get_code_as_boolean(
        Settings.SETTINGS_CALCULATE_MOKAF2T_ADA2
    )
    mokaf2at_2da2 = hr_settings.get_code_as_float(
        f"{Settings.SETTINGS_MOKAF2T_ADA2}_daraja_{employee.draja_wazifia}"
    )
    moahil = hr_settings.get_code_as_float(Settings.MOAHIL_PREFIX + employee.moahil)
    atfal = employee.atfal * hr_settings.get_code_as_float(Settings.SETTINGS_ATFAL)

    badal = Badalat_3lawat(
        draj_obj.abtdai,
        draj_obj.galaa_m3isha,
        shakhsia=draj_obj.shakhsia,
        aadoa=aadoa,
        calculate_mokaf2t_ada2=calculate_mokaf2t_ada2,
        mokaf2at_2da2=mokaf2at_2da2,
        gasima=gasima,
        atfal=atfal,
        moahil=moahil,
        ma3adin=draj_obj.ma3adin,
    )
    return round(badal.ajmali_almoratab, 2), _build_badalat_breakdown(badal)


def build_employee_audit_rows(employees):
    employee_list = list(employees)
    if not employee_list:
        return []

    emp_ids = [emp.id for emp in employee_list]

    latest_summaries = {}
    for summary in (
        PayrollSummary.objects.filter(employee_id__in=emp_ids)
        .select_related("payroll_master")
        .order_by("employee_id", "-payroll_master__year", "-payroll_master__month")
    ):
        latest_summaries.setdefault(summary.employee_id, summary)

    details_by_emp_master = {}
    latest_details = {}
    for detail in (
        PayrollDetail.objects.filter(employee_id__in=emp_ids)
        .select_related("payroll_master")
        .order_by("employee_id", "-payroll_master__year", "-payroll_master__month")
    ):
        details_by_emp_master[(detail.employee_id, detail.payroll_master_id)] = detail
        latest_details.setdefault(detail.employee_id, detail)

    missing_ids = [
        eid
        for eid in emp_ids
        if eid not in latest_summaries and eid not in latest_details
    ]

    latest_wi7da = {}
    if missing_ids:
        for detail in (
            PayrollDetailWi7datMosa3ida.objects.filter(employee_id__in=missing_ids)
            .select_related("payroll_master")
            .order_by("employee_id", "-payroll_master__year", "-payroll_master__month")
        ):
            latest_wi7da.setdefault(detail.employee_id, detail)

    latest_ta3agod = {}
    missing_ids = [eid for eid in missing_ids if eid not in latest_wi7da]
    if missing_ids:
        for detail in (
            PayrollDetailTa3agodMosimi.objects.filter(employee_id__in=missing_ids)
            .select_related("payroll_master")
            .order_by("employee_id", "-payroll_master__year", "-payroll_master__month")
        ):
            latest_ta3agod.setdefault(detail.employee_id, detail)

    latest_majlis = {}
    missing_ids = [eid for eid in missing_ids if eid not in latest_ta3agod]
    if missing_ids:
        for detail in (
            PayrollDetailMajlisEl2dara.objects.filter(employee_id__in=missing_ids)
            .select_related("payroll_master")
            .order_by("employee_id", "-payroll_master__year", "-payroll_master__month")
        ):
            latest_majlis.setdefault(detail.employee_id, detail)

    still_missing = [eid for eid in missing_ids if eid not in latest_majlis]
    need_live = bool(still_missing) or any(
        eid in latest_summaries
        and (eid, latest_summaries[eid].payroll_master_id) not in details_by_emp_master
        and eid not in latest_details
        for eid in emp_ids
    )
    hr_settings = None
    drajat_map = {}
    if need_live:
        hr_settings = HrSettings()
        drajat_map = {
            (d.draja_wazifia, d.alawa_sanawia): d
            for d in Drajat3lawat.objects.all()
        }

    rows = []
    for emp in employee_list:
        total_salary = None
        salary_breakdown = []

        if emp.id in latest_summaries:
            summary = latest_summaries[emp.id]
            total_salary = round(summary.total_salary, 2)
            matching_detail = details_by_emp_master.get(
                (emp.id, summary.payroll_master_id)
            ) or latest_details.get(emp.id)
            if matching_detail:
                badal = _badalat_from_payroll_detail(matching_detail)
                salary_breakdown = _build_badalat_breakdown(badal)
            elif hr_settings is not None:
                _, salary_breakdown = _compute_live_salary_and_breakdown(
                    emp, hr_settings, drajat_map
                )
        elif emp.id in latest_details:
            detail = latest_details[emp.id]
            badal = _badalat_from_payroll_detail(detail)
            total_salary = round(badal.ajmali_almoratab, 2)
            salary_breakdown = _build_badalat_breakdown(badal)
        elif emp.id in latest_wi7da:
            detail = latest_wi7da[emp.id]
            badal = Badalat_3lawat(
                detail.abtdai,
                detail.galaa_m3isha,
                shakhsia=detail.shakhsia,
                ma3adin=detail.ma3adin,
                calculate_mokaf2t_ada2=False,
                month=detail.payroll_master.month,
                year=detail.payroll_master.year,
            )
            total_salary = round(detail.payroll_2lsharika, 2)
            salary_breakdown = _build_badalat_breakdown(badal)
        elif emp.id in latest_ta3agod:
            detail = latest_ta3agod[emp.id]
            total_salary = round(detail.payroll_ajmali, 2)
            salary_breakdown = _format_breakdown_items(
                [("مرتب التعاقد الموسمي", total_salary, False)]
            )
        elif emp.id in latest_majlis:
            detail = latest_majlis[emp.id]
            if detail.payroll_asasi and detail.payroll_asasi > 0:
                badal_modir = BadalatModir3am(
                    abtdai=detail.payroll_asasi,
                    gasima=detail.gasima,
                    atfal=detail.atfal,
                    moahil=detail.moahil,
                )
                total_salary = round(badal_modir.ajmali_almoratab, 2)
                salary_breakdown = _build_modir3am_breakdown(badal_modir)
            else:
                total_salary = round(detail.payroll_mokaf2, 2)
                salary_breakdown = _format_breakdown_items(
                    [("مكافأة مجلس الإدارة", total_salary, False)]
                )
        elif hr_settings is not None:
            total_salary, salary_breakdown = _compute_live_salary_and_breakdown(
                emp, hr_settings, drajat_map
            )

        rows.append(
            {
                "employee": emp,
                "code": emp.code,
                "name": emp.name,
                "department": get_employee_department_display(emp),
                "general_department": get_employee_department_display(emp),
                "sub_department": get_employee_sub_department_display(emp),
                "grade": emp.get_draja_wazifia_display(),
                "alawa": emp.get_alawa_sanawia_display(),
                "total_salary": total_salary,
                "salary_breakdown": salary_breakdown,
                "salary_breakdown_json": json.dumps(
                    salary_breakdown, ensure_ascii=False
                ),
            }
        )

    return rows


class AuditPortalHomeView(LoginRequiredMixin, HrAuditPermissionMixin, View):
    template_name = "hr/audit_portal/home.html"

    def get(self, request):
        query = request.GET.get("q", "").strip()
        edara_id = request.GET.get("edara", "").strip()
        draja = request.GET.get("draja", "").strip()
        status_filter = request.GET.get("status", "").strip()
        selected_employee_id = request.GET.get("employee", "").strip()

        employees_qs = EmployeeBasic.objects.select_related(
            "hikal_wazifi",
            "hikal_wazifi__edara_3ama",
            "hikal_wazifi__edara_far3ia",
            "hikal_wazifi__gisim",
            "mosama_wazifi",
            "majlis_el2dara",
        ).order_by("code")

        if query:
            q_filter = (
                Q(name__icontains=query)
                | Q(hikal_wazifi__name__icontains=query)
                | Q(hikal_wazifi__edara_3ama__name__icontains=query)
                | Q(hikal_wazifi__edara_far3ia__name__icontains=query)
            )
            if query.isdigit():
                q_filter |= Q(code=int(query))
            employees_qs = employees_qs.filter(q_filter)

        if edara_id.isdigit():
            hikal = HikalWazifi.objects.filter(id=int(edara_id)).first()
            if hikal:
                employees_qs = employees_qs.filter(
                    hikal_wazifi__in=hikal.get_descendants(include_self=True)
                )

        if draja:
            try:
                employees_qs = employees_qs.filter(draja_wazifia=int(draja))
            except ValueError:
                pass

        if status_filter.isdigit():
            employees_qs = employees_qs.filter(status=int(status_filter))

        rows = build_employee_audit_rows(employees_qs)

        selected_profile = None
        if selected_employee_id.isdigit():
            target_id = int(selected_employee_id)
            for row in rows:
                if row["employee"].pk == target_id:
                    selected_profile = row
                    break
            if selected_profile is None:
                emp_obj = (
                    EmployeeBasic.objects.select_related(
                        "hikal_wazifi",
                        "hikal_wazifi__edara_3ama",
                        "hikal_wazifi__edara_far3ia",
                        "hikal_wazifi__gisim",
                        "mosama_wazifi",
                        "majlis_el2dara",
                    )
                    .filter(pk=target_id)
                    .first()
                )
                if emp_obj:
                    selected_profile = build_employee_audit_rows([emp_obj])[0]

        departments = HikalWazifi.objects.filter(
            elmostoa_eltanzimi=HikalWazifi.ELMOSTOA_ELTANZIMI_2DARA_3AMA
        ).order_by("name")

        department_options = [
            {
                "id": dept.id,
                "name": dept.name,
                "selected": str(dept.id) == edara_id,
            }
            for dept in departments
        ]
        draja_options = [
            {
                "code": code,
                "label": label,
                "selected": str(code) == draja,
            }
            for code, label in Drajat3lawat.DRAJAT_CHOICES.items()
        ]

        total_employees = EmployeeBasic.objects.count()

        context = {
            "rows": rows,
            "selected_profile": selected_profile,
            "query": query,
            "selected_edara": edara_id,
            "selected_draja": draja,
            "selected_status": status_filter,
            "departments": departments,
            "department_options": department_options,
            "draja_options": draja_options,
            "drajat_choices": Drajat3lawat.DRAJAT_CHOICES,
            "status_choices": EmployeeBasic.STATUS_CHOICES,
            "total_employees": total_employees,
            "departments_count": departments.count(),
            "filtered_count": len(rows),
        }
        return render(request, self.template_name, context)


class AuditEmployeeProfileView(LoginRequiredMixin, HrAuditPermissionMixin, View):

    template_name = "hr/audit_portal/employee_profile.html"

    def get(self, request, pk):
        employee = get_object_or_404(
            EmployeeBasic.objects.select_related(
                "hikal_wazifi",
                "hikal_wazifi__edara_3ama",
                "hikal_wazifi__edara_far3ia",
                "hikal_wazifi__gisim",
                "mosama_wazifi",
                "majlis_el2dara",
            ),
            pk=pk,
        )
        profile_row = build_employee_audit_rows([employee])[0]

        context = {
            "employee": employee,
            "profile": profile_row,
        }
        return render(request, self.template_name, context)
