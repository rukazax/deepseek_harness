package ru.x1o.dsh;

import android.app.job.JobParameters;
import android.app.job.JobService;

/**
 * Задание системы: раз в 6 часов собрать здоровье и отправить в папку обмена.
 *
 * JobScheduler вместо WorkManager — приложение собирается без Gradle и без AndroidX.
 * Работа уходит в отдельный поток, поэтому главный поток не блокируется.
 */
public class HealthJobService extends JobService {

    @Override
    public boolean onStartJob(JobParameters params) {
        AppLog.i("health", "job start id=" + params.getJobId());
        HealthSync.runNow(this, false, (ok, message, data) -> {
            AppLog.i("health", "job finish id=" + params.getJobId() + " ok=" + ok
                    + " " + (message == null ? "" : message));
            jobFinished(params, !ok);
        });
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        AppLog.w("health", "job stopped id=" + params.getJobId());
        return true;
    }
}
