// Lo que suena en Windows y sus mandos. Batuta lo tiene abierto y habla con él por texto:
// por la entrada le llegan órdenes (una por línea) y por la salida cuenta qué suena, en JSON.
//
// Usa los mandos de música de Windows (los mismos de las teclas multimedia), así que no hace falta
// iniciar sesión en nada. El volumen es solo el del programa que suena, no el del ordenador.

using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using Windows.Foundation;
using Windows.Media;
using Windows.Media.Control;
using Windows.Storage.Streams;

static class Musica
{
    static GlobalSystemMediaTransportControlsSessionManager gestor;
    static GlobalSystemMediaTransportControlsSession sesion;
    static readonly AutoResetEvent toca = new AutoResetEvent(true);
    static readonly ConcurrentQueue<string> ordenes = new ConcurrentQueue<string>();
    static volatile bool soloSpotify = true;
    static string ultimo = "", caratula = "", cual = "";
    static DateTime desde; // desde cuándo suena esta canción
    static volatile bool mirar; // hay que volver a leer la carátula

    static void Main()
    {
        Console.OutputEncoding = new UTF8Encoding(false);
        gestor = Esperar(GlobalSystemMediaTransportControlsSessionManager.RequestAsync());
        gestor.SessionsChanged += delegate { toca.Set(); };
        gestor.CurrentSessionChanged += delegate { toca.Set(); };
        new Thread(Escuchar) { IsBackground = true }.Start();
        while (true)
        {
            toca.WaitOne(2000); // cada dos segundos también, por el volumen
            string orden;
            while (ordenes.TryDequeue(out orden))
            {
                try { Cumplir(orden); } catch (Exception e) { Console.Error.WriteLine(orden + ": " + e.Message); }
            }
            try { Contar(); } catch (Exception e) { Console.Error.WriteLine(e.Message); sesion = null; }
        }
    }

    static void Escuchar()
    {
        string linea;
        while ((linea = Console.In.ReadLine()) != null) { ordenes.Enqueue(linea.Trim()); toca.Set(); }
        Environment.Exit(0); // Batuta ya no está
    }

    static T Esperar<T>(IAsyncOperation<T> tarea)
    {
        using (var lista = new ManualResetEventSlim())
        {
            tarea.Completed = delegate { try { lista.Set(); } catch (ObjectDisposedException) { } };
            if (!lista.Wait(4000)) throw new TimeoutException("Windows no contesta");
            return tarea.GetResults();
        }
    }

    // ── Qué suena ──

    static bool EsSpotify(GlobalSystemMediaTransportControlsSession s)
    {
        return s.SourceAppUserModelId.IndexOf("spotify", StringComparison.OrdinalIgnoreCase) >= 0;
    }

    static bool Suena(GlobalSystemMediaTransportControlsSession s)
    {
        return s.GetPlaybackInfo().PlaybackStatus == GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
    }

    static void Elegir()
    {
        var todas = gestor.GetSessions();
        var nueva = todas.FirstOrDefault(EsSpotify);
        if (!soloSpotify && (nueva == null || !Suena(nueva))) nueva = todas.FirstOrDefault(Suena) ?? nueva ?? gestor.GetCurrentSession();
        if (nueva != null && sesion != null && nueva.SourceAppUserModelId == sesion.SourceAppUserModelId) return;
        if (sesion != null)
        {
            sesion.MediaPropertiesChanged -= CambiaCancion;
            sesion.PlaybackInfoChanged -= CambiaEstado;
            sesion.TimelinePropertiesChanged -= CambiaTiempo;
        }
        sesion = nueva;
        if (sesion == null) return;
        sesion.MediaPropertiesChanged += CambiaCancion;
        sesion.PlaybackInfoChanged += CambiaEstado;
        sesion.TimelinePropertiesChanged += CambiaTiempo;
    }

    static void CambiaCancion(GlobalSystemMediaTransportControlsSession s, MediaPropertiesChangedEventArgs e) { mirar = true; toca.Set(); }
    static void CambiaEstado(GlobalSystemMediaTransportControlsSession s, PlaybackInfoChangedEventArgs e) { toca.Set(); }
    static void CambiaTiempo(GlobalSystemMediaTransportControlsSession s, TimelinePropertiesChangedEventArgs e) { toca.Set(); }

    static void Contar()
    {
        Elegir();
        if (sesion == null) { caratula = cual = ""; Decir("{\"hay\":false}", ""); return; }
        var info = sesion.GetPlaybackInfo();
        var mandos = info.Controls;
        var tiempo = sesion.GetTimelineProperties();
        var cancion = Esperar(sesion.TryGetMediaPropertiesAsync());
        bool suena = Suena(sesion);
        double dura = (tiempo.EndTime - tiempo.StartTime).TotalSeconds, va = (tiempo.Position - tiempo.StartTime).TotalSeconds;
        double inicio = 0; // hora (en segundos) a la que habría empezado la canción: no cambia mientras suena seguida
        if (dura > 0)
        {
            var hace = suena ? (DateTimeOffset.UtcNow - tiempo.LastUpdatedTime).TotalSeconds : 0;
            if (hace > 0 && hace < 86400) va += hace * (info.PlaybackRate ?? 1);
            va = Math.Max(0, Math.Min(va, dura));
            if (suena) inicio = (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds - va;
        }
        float volumen = Volumen.Leer(sesion.SourceAppUserModelId);
        var datos = new StringBuilder("{\"hay\":true");
        Texto(datos, "app", EsSpotify(sesion) ? "Spotify" : sesion.SourceAppUserModelId);
        Texto(datos, "titulo", cancion.Title);
        Texto(datos, "artista", cancion.Artist);
        Texto(datos, "album", cancion.AlbumTitle);
        Dato(datos, "suena", suena);
        Dato(datos, "siguiente", mandos.IsNextEnabled);
        Dato(datos, "anterior", mandos.IsPreviousEnabled);
        Dato(datos, "mover", mandos.IsPlaybackPositionEnabled && dura > 0);
        if (mandos.IsShuffleEnabled) Dato(datos, "mezclar", info.IsShuffleActive ?? false);
        if (mandos.IsRepeatEnabled) Texto(datos, "repetir", info.AutoRepeatMode == MediaPlaybackAutoRepeatMode.Track ? "una" : info.AutoRepeatMode == MediaPlaybackAutoRepeatMode.List ? "todas" : "no");
        Numero(datos, "dura", dura);
        if (volumen >= 0) Numero(datos, "volumen", volumen);
        // La posición va aparte: cambia sola, y no merece la pena avisar por eso
        var comun = datos.ToString() + (suena ? Math.Round(inicio).ToString(CultureInfo.InvariantCulture) : Math.Round(va).ToString(CultureInfo.InvariantCulture));
        Numero(datos, "va", va);
        Decir(datos.Append('}').ToString(), comun);
        // La carátula suele llegar algo después que el título, así que se mira durante un rato
        var esta = sesion.SourceAppUserModelId + cancion.Title + cancion.Artist;
        if (esta != cual) { cual = esta; desde = DateTime.UtcNow; }
        var lleva = (DateTime.UtcNow - desde).TotalSeconds;
        if (cancion.Thumbnail == null)
        {
            if (caratula != "" && lleva > 3) { caratula = ""; Console.WriteLine("{\"caratula\":\"\"}"); }
        }
        else if (mirar || lleva < 10) { mirar = false; Caratula(cancion); }
    }

    static void Caratula(GlobalSystemMediaTransportControlsSessionMediaProperties cancion)
    {
        byte[] imagen;
        using (var origen = Esperar(cancion.Thumbnail.OpenReadAsync()))
        using (var lector = new DataReader(origen.GetInputStreamAt(0)))
        {
            if (origen.Size == 0 || origen.Size > 8000000) return;
            imagen = new byte[Esperar(lector.LoadAsync((uint)origen.Size))];
            lector.ReadBytes(imagen);
        }
        string huella;
        using (var md5 = MD5.Create()) huella = Convert.ToBase64String(md5.ComputeHash(imagen));
        if (huella == caratula) return;
        caratula = huella;
        Console.WriteLine("{\"caratula\":\"" + Convert.ToBase64String(imagen) + "\"}");
    }

    static void Decir(string datos, string comun)
    {
        if (comun == "") comun = datos;
        if (comun == ultimo) return;
        ultimo = comun;
        Console.WriteLine(datos);
    }

    static void Dato(StringBuilder s, string nombre, bool v) { s.Append(",\"" + nombre + "\":" + (v ? "true" : "false")); }
    static void Numero(StringBuilder s, string nombre, double v) { s.Append(",\"" + nombre + "\":" + Math.Round(v, 2).ToString(CultureInfo.InvariantCulture)); }
    static void Texto(StringBuilder s, string nombre, string v)
    {
        s.Append(",\"" + nombre + "\":\"");
        foreach (char c in v ?? "") s.Append(c == '"' || c == '\\' ? "\\" + c : c < ' ' ? " " : c.ToString());
        s.Append('"');
    }

    // ── Órdenes ──

    static void Cumplir(string orden)
    {
        var trozos = orden.Split(' ');
        double n = 0;
        if (trozos.Length > 1) double.TryParse(trozos[1], NumberStyles.Float, CultureInfo.InvariantCulture, out n);
        if (trozos[0] == "solo") { soloSpotify = n != 0; ultimo = ""; return; }
        if (trozos[0] == "abrir") { Process.Start("spotify:"); return; }
        Elegir();
        if (sesion == null) return;
        var info = sesion.GetPlaybackInfo();
        switch (trozos[0])
        {
            case "pausa": Esperar(sesion.TryTogglePlayPauseAsync()); break;
            case "siguiente": Esperar(sesion.TrySkipNextAsync()); break;
            case "anterior": Esperar(sesion.TrySkipPreviousAsync()); break;
            case "ir": Esperar(sesion.TryChangePlaybackPositionAsync((long)((sesion.GetTimelineProperties().StartTime.TotalSeconds + n) * TimeSpan.TicksPerSecond))); break;
            case "mezclar": Esperar(sesion.TryChangeShuffleActiveAsync(!(info.IsShuffleActive ?? false))); break;
            case "repetir":
                var modo = info.AutoRepeatMode ?? MediaPlaybackAutoRepeatMode.None;
                Esperar(sesion.TryChangeAutoRepeatModeAsync(modo == MediaPlaybackAutoRepeatMode.None ? MediaPlaybackAutoRepeatMode.List : modo == MediaPlaybackAutoRepeatMode.List ? MediaPlaybackAutoRepeatMode.Track : MediaPlaybackAutoRepeatMode.None));
                break;
            case "volumen": Volumen.Poner(sesion.SourceAppUserModelId, (float)Math.Max(0, Math.Min(1, n))); break;
        }
    }
}

// ── El volumen de un solo programa, como en el mezclador de Windows ──

static class Volumen
{
    static float Recorrer(string app, float nuevo)
    {
        // "Spotify.exe", "Chrome" o "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"
        var nombre = app.Split('!').Last();
        if (nombre.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) nombre = nombre.Substring(0, nombre.Length - 4);
        float leido = -1;
        IMMDevice aparato;
        IMMDeviceCollection aparatos;
        var lista = (IMMDeviceEnumerator)new MMDeviceEnumerator();
        // En todas las salidas, porque puede sonar por unos cascos que no son la principal
        lista.EnumAudioEndpoints(0, 1, out aparatos);
        int cuantos;
        aparatos.GetCount(out cuantos);
        for (int a = 0; a < cuantos; a++)
        {
            aparatos.Item(a, out aparato);
            object o;
            var id = typeof(IAudioSessionManager2).GUID;
            aparato.Activate(ref id, 23, IntPtr.Zero, out o);
            IAudioSessionEnumerator sesiones;
            ((IAudioSessionManager2)o).GetSessionEnumerator(out sesiones);
            int n;
            sesiones.GetCount(out n);
            for (int i = 0; i < n; i++)
            {
                IAudioSessionControl2 s;
                sesiones.GetSession(i, out s);
                uint pid;
                s.GetProcessId(out pid);
                string proceso;
                try { using (var p = Process.GetProcessById((int)pid)) proceso = p.ProcessName; } catch (ArgumentException) { continue; }
                if (!proceso.Equals(nombre, StringComparison.OrdinalIgnoreCase)) continue;
                var v = (ISimpleAudioVolume)s;
                var nadie = Guid.Empty;
                if (nuevo >= 0) v.SetMasterVolume(nuevo, ref nadie);
                float este;
                v.GetMasterVolume(out este);
                leido = Math.Max(leido, este);
            }
        }
        return leido;
    }

    public static float Leer(string app) { try { return Recorrer(app, -1); } catch (COMException) { return -1; } }
    public static void Poner(string app, float v) { Recorrer(app, v); }

    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumerator { }
    [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IMMDeviceEnumerator { void EnumAudioEndpoints(int flujo, int estado, out IMMDeviceCollection aparatos); }
    [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IMMDeviceCollection { void GetCount(out int n); void Item(int i, out IMMDevice aparato); }
    [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IMMDevice { void Activate(ref Guid id, int contexto, IntPtr nada, [MarshalAs(UnmanagedType.IUnknown)] out object o); }
    [ComImport, Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAudioSessionManager2 { void _1(); void _2(); void GetSessionEnumerator(out IAudioSessionEnumerator sesiones); }
    [ComImport, Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAudioSessionEnumerator { void GetCount(out int n); void GetSession(int i, out IAudioSessionControl2 s); }
    [ComImport, Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAudioSessionControl2 { void _1(); void _2(); void _3(); void _4(); void _5(); void _6(); void _7(); void _8(); void _9(); void _10(); void _11(); void GetProcessId(out uint pid); }
    [ComImport, Guid("87CE5498-68D6-44E5-9215-6DA47EF883D8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ISimpleAudioVolume { void SetMasterVolume(float v, ref Guid quien); void GetMasterVolume(out float v); }
}
