// Espera a oír «Oye Windows» u «Oye Groq». Usa el reconocedor de voz que ya trae Windows, así que
// todo pasa en este ordenador. No abre el micrófono: el sonido se lo da Batuta por la entrada
// (16000 muestras por segundo, de 16 bits) y él contesta por la salida, una línea por cosa oída:
//   quiza                       parece que empieza a llamarte
//   oye 0.77 1.20 3.45 sola     te ha llamado: seguridad, desde qué segundo, hasta cuál, y si no ha dicho más
//   nada                        al final no era nada
//   no 0.80 1.20 1.90           ha dicho «no», «para» o «cancela»
//   calla 0.80 1.20 1.90        ha dicho «cállate», «basta» o «déjalo»

using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Speech.AudioFormat;
using System.Speech.Recognition;
using System.Threading;

static class Oido
{
    static readonly string[] Llamadas = { "oye Windows", "oye Groq", "oye Grok" };
    static readonly string[] Noes = { "no", "para", "cancela", "cancélalo", "espera", "párate", "para ya" };
    static readonly string[] Callas = { "cállate", "calla", "cállate ya", "cállate Batuta", "silencio", "basta", "basta ya", "déjalo" };

    static int Main()
    {
        var es = CultureInfo.GetCultureInfo("es-ES");
        var hay = SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(r => r.Culture.Equals(es))
               ?? SpeechRecognitionEngine.InstalledRecognizers().FirstOrDefault(r => r.Culture.TwoLetterISOLanguageName == "es");
        if (hay == null) { Decir("sin-idioma"); return 2; }
        using (var motor = new SpeechRecognitionEngine(hay))
        {
            motor.LoadGrammar(Frase(hay.Culture, "sola", false, false, Llamadas));
            motor.LoadGrammar(Frase(hay.Culture, "oye", false, true, Llamadas));
            motor.LoadGrammar(Frase(hay.Culture, "oye", true, true, Llamadas)); // con alguien hablando por detrás
            motor.LoadGrammar(Frase(hay.Culture, "no", false, false, Noes));
            motor.LoadGrammar(Frase(hay.Culture, "calla", false, false, Callas));
            motor.LoadGrammar(new DictationGrammar { Name = "otra cosa" }); // lo que no te llama tiene que encajar en algún sitio
            motor.EndSilenceTimeout = TimeSpan.FromSeconds(0.25);
            motor.EndSilenceTimeoutAmbiguous = TimeSpan.FromSeconds(0.35);
            // Con las dos palabras ya dichas se sabe casi seguro, sin esperar a que acabe la frase
            motor.SpeechHypothesized += (_, e) => { if (Llama(e.Result) && e.Result.Words.Count >= 2 && e.Result.Confidence >= 0.6) Decir("quiza"); };
            motor.SpeechRecognitionRejected += (_, e) => Decir("nada");
            motor.SpeechRecognized += (_, e) =>
            {
                var r = e.Result;
                var que = Llama(r) ? "oye" : r.Grammar.Name == "no" || r.Grammar.Name == "calla" ? r.Grammar.Name : "nada";
                if (que == "nada" || r.Audio == null) { Decir("nada"); return; }
                var desde = r.Audio.AudioPosition.TotalSeconds;
                Decir(string.Format(CultureInfo.InvariantCulture, "{0} {1:0.00} {2:0.00} {3:0.00}{4}", que, r.Confidence, desde, desde + r.Audio.Duration.TotalSeconds, r.Grammar.Name == "sola" ? " sola" : ""));
            };
            var fin = new ManualResetEvent(false);
            motor.RecognizeCompleted += (_, e) => fin.Set();
            motor.SetInputToAudioStream(new Chorro(Console.OpenStandardInput()), new SpeechAudioFormatInfo(16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono));
            motor.RecognizeAsync(RecognizeMode.Multiple);
            Decir("listo");
            fin.WaitOne(); // se cierra la entrada: Batuta ya no está
        }
        return 0;
    }

    static bool Llama(RecognitionResult r) { return r.Grammar != null && (r.Grammar.Name == "oye" || r.Grammar.Name == "sola"); }

    static Grammar Frase(CultureInfo idioma, string nombre, bool antes, bool sigue, string[] frases)
    {
        var g = new GrammarBuilder { Culture = idioma };
        if (antes) g.AppendDictation();
        g.Append(new Choices(frases));
        if (sigue) g.AppendDictation();
        return new Grammar(g) { Name = nombre };
    }

    static readonly object turno = new object();
    static void Decir(string linea) { lock (turno) { Console.Out.WriteLine(linea); Console.Out.Flush(); } }
}

/// <summary>La entrada, como el sonido sin fin que espera el reconocedor: siempre llena lo que le piden.</summary>
sealed class Chorro : Stream
{
    readonly Stream de;
    long leido;
    public Chorro(Stream de) { this.de = de; }
    public override int Read(byte[] donde, int desde, int cuanto)
    {
        int hay = 0;
        while (hay < cuanto)
        {
            int n = de.Read(donde, desde + hay, cuanto - hay);
            if (n <= 0) break;
            hay += n;
        }
        leido += hay;
        return hay;
    }
    public override bool CanRead { get { return true; } }
    public override bool CanSeek { get { return false; } }
    public override bool CanWrite { get { return false; } }
    public override long Length { get { return -1; } }
    public override long Position { get { return leido; } set { } }
    public override long Seek(long a, SeekOrigin b) { return leido; }
    public override void SetLength(long v) { }
    public override void Write(byte[] b, int d, int c) { }
    public override void Flush() { }
}
